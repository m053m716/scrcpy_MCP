import argparse
import os
import shutil
import subprocess
from pathlib import Path

from .workspace import configure, launch


def setup(path: Path, open_editor: bool) -> None:
    try:
        configure(path)
        if open_editor:
            launch(path)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"scrcpy-mcp: {exc}") from exc


def vscode() -> None:
    parser = argparse.ArgumentParser(prog="scrcpy-mcp-vscode", description="Configure an app workspace and open VS Code.")
    parser.add_argument("workspace", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--no-open", action="store_true", help="Configure the workspace without launching the editor")
    args = parser.parse_args()
    setup(args.workspace, not args.no_open)


def main() -> None:
    parser = argparse.ArgumentParser(prog="scrcpy-mcp")
    subs = parser.add_subparsers(dest="command", required=True)
    server = subs.add_parser("serve", help="Run the MCP stdio transport")
    server.add_argument("--workspace", type=Path, default=Path.cwd())
    server.add_argument("--adb", help="Path to your Android Platform Tools adb executable")
    server.add_argument("--serial", help="Pin to this ADB serial (otherwise honor ANDROID_SERIAL)")
    mirror = subs.add_parser("mirror", help="Open the local scrcpy executable on the selected device")
    mirror.add_argument("--scrcpy", default=shutil.which("scrcpy") or "scrcpy", help="Path to scrcpy")
    mirror.add_argument("--adb", help="Path to Android Platform Tools adb")
    mirror.add_argument("--serial", help="Device identifier from adb devices")
    config = subs.add_parser("configure", help="Install project-local MCP settings and skill")
    config.add_argument("workspace", type=Path, nargs="?", default=Path.cwd())
    args = parser.parse_args()
    if args.command == "configure":
        setup(args.workspace, False)
        return
    if args.command == "mirror":
        from .device import Android, adb_path
        backend = Android(adb_path(args.adb, args.scrcpy))
        try:
            serial = backend.select(args.serial or os.environ.get("ANDROID_SERIAL"))
            result = subprocess.run([args.scrcpy, "-s", serial],
                                    env={**os.environ, "ADB": backend.executable}, check=False)
        except (OSError, ValueError) as exc:
            parser.exit(1, f"scrcpy-mcp: {exc}\n")
        raise SystemExit(result.returncode)
    if not args.workspace.is_dir():
        parser.error("--workspace must be an existing directory")
    from .server import serve
    serve(args.workspace.resolve(), args.adb, args.serial)
