"""Install project-local editor configuration and a discoverable skill."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from importlib.resources import files
from pathlib import Path

SERVER = "scrcpy-mcp"
# Mask comments without moving character offsets. Quoted strings take precedence.
JSONC = re.compile(r'"(?:\\.|[^"\\])*"|//[^\r\n]*|/\*[\s\S]*?\*/')
TRAILING = re.compile(r'"(?:\\.|[^"\\])*"|,(?=\s*[}\]])')


def vscode_config(source: str, entry: dict) -> str:
    if not source.strip():
        return json.dumps({"servers": {SERVER: entry}}, indent=2) + "\n"
    clean = JSONC.sub(lambda m: " " * len(m[0]) if m[0].startswith("/") else m[0], source)
    clean = TRAILING.sub(lambda m: " " if m[0] == "," else m[0], clean)
    config = json.loads(clean)
    if not isinstance(config, dict) or not isinstance(config.get("servers", {}), dict):
        raise ValueError("Expected a JSON object with a servers object in .vscode/mcp.json.")
    if SERVER in config.get("servers", {}):
        if config["servers"][SERVER] != entry:
            raise ValueError("Existing VS Code scrcpy-mcp entry differs. Review it before configuring.")
        return source
    # Insert one property into the existing object, retaining comments and unrelated settings.
    root = clean.index("{")
    target = root
    value = {"servers": {SERVER: entry}}
    if "servers" in config:
        # Walk top-level properties with a real JSON decoder to skip nested values and strings.
        decoder = json.JSONDecoder()
        index = root + 1
        while True:
            index += len(clean[index:]) - len(clean[index:].lstrip())
            key, end = decoder.raw_decode(clean, index)
            index = clean.index(":", end) + 1
            index += len(clean[index:]) - len(clean[index:].lstrip())
            if key == "servers":
                target = index
                break
            _, end = decoder.raw_decode(clean, index)
            index = clean.index(",", end) + 1
        value = {SERVER: entry}
    populated = bool(config if target == root else config["servers"])
    insert = json.dumps(value, indent=2)[1:-1].rstrip() + ("," if populated else "") + "\n"
    return source[:target+1] + insert + source[target+1:]


def project_mcp_config(source: str, entry: dict) -> str:
    """Merge our stdio entry into a project-root .mcp.json."""
    try:
        config = json.loads(source) if source.strip() else {}
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid .mcp.json: {exc}") from exc
    if not isinstance(config, dict) or not isinstance(config.get("mcpServers", {}), dict):
        raise ValueError("Expected a JSON object with an mcpServers object in .mcp.json.")
    servers = config.setdefault("mcpServers", {})
    if SERVER in servers:
        existing = servers[SERVER]
        if (not isinstance(existing, dict) or existing.get("type", "stdio") != "stdio"
                or any(existing.get(k) != v for k, v in entry.items())):
            raise ValueError("Existing .mcp.json scrcpy-mcp entry differs. Review it before configuring.")
        return source
    servers[SERVER] = {"type": "stdio", **entry}
    return json.dumps(config, indent=2, ensure_ascii=False) + "\n"


def codex_config(source: str, entry: dict) -> str:
    current = tomllib.loads(source).get("mcp_servers", {})
    if SERVER in current:
        if any(current[SERVER].get(k) != v for k, v in entry.items()):
            raise ValueError("Existing Codex scrcpy-mcp entry differs. Review it before configuring.")
        return source
    block = f"[mcp_servers.{SERVER}]\n" + "".join(
        f"{k} = {json.dumps(v, ensure_ascii=False)}\n" for k, v in entry.items()
    )
    updated = source + ("\n\n" if source else "") + block
    tomllib.loads(updated)
    return updated


def replace_file(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        staged = Path(stream.name)
    try:
        staged.write_bytes(data.encode("utf-8"))
        if path.exists():
            shutil.copymode(path, staged)
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def configure(workspace: Path) -> None:
    workspace = workspace.resolve(strict=True)
    if not workspace.is_dir():
        raise ValueError("Choose an existing workspace directory.")
    args = ["-m", "scrcpy_mcp", "serve", "--workspace", str(workspace)]
    entry = {"command": sys.executable, "args": args}
    skill = files("scrcpy_mcp").joinpath("skills", SERVER, "SKILL.md").read_text(encoding="utf-8")
    changes = {}
    for name in (".mcp.json", ".vscode/mcp.json", ".codex/config.toml", ".agents/skills/scrcpy-mcp/SKILL.md"):
        path = workspace / name
        if not path.resolve().is_relative_to(workspace):
            raise ValueError(f"{name} points outside the workspace.")
        old = path.read_bytes().decode("utf-8-sig") if path.exists() else ""
        if name == ".mcp.json":
            new = project_mcp_config(old, entry)
        elif name == ".vscode/mcp.json":
            new = vscode_config(old, {"type": "stdio", **entry})
        elif name.endswith("toml"):
            new = codex_config(old, entry)
        else:
            if old and old.replace("\r\n", "\n") != skill:
                raise ValueError(f"Existing skill differs. Review {path} before configuring.")
            new = old or skill
        if new != old:
            changes[path] = new
    for path, data in changes.items():
        replace_file(path, data)
        print(f"Configured {path}")


def launch(workspace: Path) -> None:
    binary = shutil.which("code")
    if not binary:
        raise ValueError("Workspace configured. Open it manually or put the VS Code 'code' launcher on PATH.")
    if os.name == "nt" and Path(binary).suffix.lower() in {".cmd", ".bat"}:
        # Use the actual Windows executable so workspace paths never pass through cmd.exe.
        exe = Path(binary).resolve().parent.parent / "Code.exe"
        if not exe.is_file():
            raise ValueError(f"Workspace configured. Open {workspace} in VS Code.")
        binary = str(exe)
    subprocess.Popen([binary, str(workspace.resolve())])
