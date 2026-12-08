import json
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from scrcpy_mcp.cli import main
from scrcpy_mcp.device import save_png
from scrcpy_mcp.workspace import configure, vscode_config


class SetupTests(unittest.TestCase):
    def test_add_without_changes_to_existing_editor_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".vscode").mkdir()
            editor = root / ".vscode/mcp.json"
            editor.write_text('''{
  // My servers
  "inputs": [{"servers":"ignored,]"}],
  "servers": { /* keep */ "other": {"command":"https://host"}, },
}''')
            (root / ".codex").mkdir()
            codex = root / ".codex/config.toml"
            codex.write_text('[mcp_servers.other]\ncommand = "other"\n')
            configure(root)
            result = editor.read_text()
            self.assertIn('/* keep */ "other": {"command":"https://host"}', result)
            self.assertIn('// My servers', result)
            config = tomllib.loads(codex.read_text())["mcp_servers"]
            self.assertEqual(set(config), {"other", "scrcpy-mcp"})
            self.assertEqual(config["scrcpy-mcp"]["args"][-1], str(root.resolve()))
            skill = root / ".agents/skills/scrcpy-mcp/SKILL.md"
            self.assertIn("Android Studio", skill.read_text(encoding="utf-8"))
            before = [p.read_bytes() for p in (editor, codex, skill)]
            configure(root)
            self.assertEqual(before, [p.read_bytes() for p in (editor, codex, skill)])
            skill.write_text("my edited skill")
            with self.assertRaisesRegex(ValueError, "Existing skill differs"):
                configure(root)
            self.assertEqual(skill.read_text(), "my edited skill")

    def test_vscode_new_or_missing_servers(self):
        for source in ("", "{}", '{"inputs":[]}', '{"servers":{}}'):
            result = json.loads(vscode_config(source, {"command": "cmd"}))
            self.assertEqual(result["servers"]["scrcpy-mcp"]["command"], "cmd")

    def test_existing_config_conflict_preflight(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".codex").mkdir()
            (root / ".codex/config.toml").write_text('[mcp_servers.scrcpy-mcp]\ncommand="custom"')
            with self.assertRaisesRegex(ValueError, "differs"):
                configure(root)
            self.assertFalse((root / ".vscode/mcp.json").exists())

    def test_mirror_uses_selected_serial_and_adb(self):
        with patch.object(sys, "argv", ["scrcpy-mcp", "mirror", "--serial", "wifi-01",
                                       "--adb", "/sdk/adb", "--scrcpy", "/tools/scrcpy"]), \
             patch("scrcpy_mcp.device.Android.select", return_value="wifi-01") as select, \
             patch("scrcpy_mcp.cli.subprocess.run") as run:
            run.return_value.returncode = 0
            with self.assertRaises(SystemExit) as done:
                main()
            self.assertEqual(done.exception.code, 0)
            select.assert_called_once_with("wifi-01")
            self.assertEqual(run.call_args.args[0], ["/tools/scrcpy", "-s", "wifi-01"])
            self.assertEqual(run.call_args.kwargs["env"]["ADB"], "/sdk/adb")

    def test_artifact_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("AUX.png", "com1.png", "a/b.png", "x.jpg", "c:x.png"):
                with self.assertRaises(ValueError):
                    save_png(root, name, b"x")
            save_png(root, "01-example.png", b"a")
            with self.assertRaises(FileExistsError):
                save_png(root, "01-example.png", b"b")
            self.assertEqual((root / "01-example.png").read_bytes(), b"a")
