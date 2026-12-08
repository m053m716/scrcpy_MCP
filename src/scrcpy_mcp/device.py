"""Fixed ADB operations for the default Android display. Commands never use a host shell."""
import os
import re
import shutil
import struct
import subprocess
import uuid
from pathlib import Path


def adb_path(configured: str | None, scrcpy: str | None = None) -> str:
    configured = configured or os.environ.get("ADB")
    if configured:
        return configured
    for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT", "LOCALAPPDATA"):
        if base := os.environ.get(key):
            sdk = Path(base) / "Android/Sdk" if key == "LOCALAPPDATA" else Path(base)
            candidate = sdk / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
            if candidate.is_file():
                return str(candidate)
    if found := shutil.which("adb"):
        return found
    mirror = scrcpy or shutil.which("scrcpy")
    if mirror:
        sibling = Path(mirror).resolve().with_name("adb.exe" if os.name == "nt" else "adb")
        if sibling.is_file():
            return str(sibling)
    return "adb"


class Android:
    def __init__(self, executable: str | None):
        self.executable = adb_path(executable)

    def run(self, *args: str, seconds: int = 20) -> bytes:
        try:
            result = subprocess.run([self.executable, *args], capture_output=True,
                                    timeout=seconds, stdin=subprocess.DEVNULL, check=False)
        except FileNotFoundError as exc:
            raise ValueError("ADB missing. Set ANDROID_HOME, add platform-tools to PATH, or pass --adb.") from exc
        except subprocess.TimeoutExpired as exc:
            raise ValueError("ADB timed out. Inspect the phone before repeating a gesture.") from exc
        if result.returncode:
            message = (result.stderr or result.stdout).decode(errors="replace").strip()[:1000]
            raise ValueError(f"ADB failed ({result.returncode}): {message}")
        return result.stdout

    def select(self, requested: str | None) -> str:
        rows = [line.split() for line in self.run("devices").decode().splitlines()]
        devices = {r[0]: r[1] for r in rows if len(r) >= 2 and r[0] != "List"}
        if requested:
            if devices.get(requested) != "device":
                raise ValueError(f"Requested device is {devices.get(requested, 'absent')}. Check Android Studio pairing.")
            return requested
        if len(devices) == 1 and "device" in devices.values():
            return next(iter(devices))
        raise ValueError(f"Select an authorized device with serial=... Available devices: {devices or 'none'}")

    def png(self, serial: str) -> tuple[bytes, int, int]:
        data = self.run("-s", serial, "exec-out", "screencap", "-p")
        if (len(data) < 45 or not data.startswith(b"\x89PNG\r\n\x1a\n")
                or data[12:16] != b"IHDR" or not data.endswith(b"IEND\xaeB`\x82")):
            raise ValueError("ADB returned an incomplete or invalid screenshot.")
        width, height = struct.unpack_from(">II", data, 16)
        if not width or not height:
            raise ValueError("Invalid screen dimensions.")
        return data, width, height

    def shell(self, serial: str, *args: str) -> bytes:
        return self.run("-s", serial, "shell", *args)

    def hierarchy(self, serial: str) -> str:
        target = f"/data/local/tmp/scrcpy_mcp_{uuid.uuid4().hex}.xml"
        try:
            self.shell(serial, "uiautomator", "dump", target)
            xml = self.run("-s", serial, "exec-out", "cat", target).decode("utf-8", "replace")
            if "<hierarchy" not in xml:
                raise ValueError("Android did not return a UI hierarchy. Use screenshot instead.")
            return xml
        finally:
            self.shell(serial, "rm", "-f", target)

    def logs(self, serial: str, package: str, lines: int) -> str:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+", package):
            raise ValueError("Expected an Android package name, e.g. org.example.app.")
        if not 1 <= lines <= 300:
            raise ValueError("lines must be in 1..300.")
        pids = self.shell(serial, "pidof", package).decode().split()
        if len(pids) != 1 or not re.fullmatch("[0-9]+", pids[0]):
            raise ValueError("The app needs one running main process for this log query.")
        data = self.run("-s", serial, "logcat", "-d", "-t", str(lines), "--pid", pids[0], "-v", "threadtime")
        return data.decode(errors="replace")[-60000:] or "(No matching buffered messages.)"


def save_png(folder: Path, name: str, data: bytes) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}\.png", name, re.I):
        raise ValueError("Use a plain file name such as 01-settings.png.")
    if re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])\.png", name, re.I):
        raise ValueError("Reserved Windows filename.")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    with path.open("xb") as stream:
        try:
            stream.write(data)
            stream.flush()
        except OSError:
            stream.close()
            path.unlink(missing_ok=True)
            raise
    return path
