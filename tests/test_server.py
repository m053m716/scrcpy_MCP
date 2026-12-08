import base64
import json
import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from fake_adb import png


class StdioTest(unittest.TestCase):
    def test_full_client_session(self):
        with tempfile.TemporaryDirectory() as folder:
            anyio.run(self.workflow, Path(folder))

    async def workflow(self, folder):
        fake = Path(__file__).with_name("fake_adb.py").resolve()
        if os.name == "nt":
            adb = folder / "fake-adb.cmd"
            adb.write_text(f'@echo off\r\n"{sys.executable}" "{fake}" %*\r\n')
        else:
            adb = folder / "fake-adb"
            adb.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(fake))} "$@"\n')
            adb.chmod(0o755)
        devices = folder / "devices"
        devices.write_text("wifi-01\tdevice\nemulator-01\tdevice")
        env = {**os.environ, "FAKE_ANDROID": str(folder), "ANDROID_SERIAL": ""}
        params = StdioServerParameters(command=sys.executable, env=env, args=[
            "-m", "scrcpy_mcp", "serve", "--adb", str(adb), "--workspace", str(folder)])
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()
            tools = {t.name for t in (await client.list_tools()).tools}
            self.assertEqual(tools, {"begin_task", "end_task", "screenshot", "ui_tree", "app_logcat",
                                     "tap", "swipe", "long_press", "press_key", "type_text"})

            async def call(name, fail=False, **args):
                result = await client.call_tool(name, args)
                self.assertEqual(result.isError, fail, (name, result.content[:1]))
                return result.content

            await call("screenshot", fail=True)
            await call("begin_task", fail=True, user_request="implement this feature")
            await call("tap", fail=True, x=5, y=5)
            self.assertFalse((folder / "trace").exists())
            phrase = "Use scrpy MCP tools to document settings"
            err = await call("begin_task", fail=True, user_request=phrase)
            self.assertIn("emulator-01", err[0].text)
            await call("begin_task", user_request=phrase, device_serial="wifi-01")
            await call("tap", fail=True, x=5, y=5)
            screenshot = await call("screenshot", filename="01-settings.png")
            self.assertIn("80 x 120", screenshot[0].text)
            self.assertEqual(screenshot[1].mimeType, "image/png")
            self.assertEqual(base64.b64decode(screenshot[1].data), png())
            self.assertEqual((folder / "docs/screenshots/01-settings.png").read_bytes(), png())
            await call("screenshot", fail=True, filename="01-settings.png")
            await call("screenshot", fail=True, filename="../escape.png")
            await call("tap", fail=True, x=80, y=119)
            await call("tap", x=20, y=30)
            await call("swipe", x1=10, y1=12, x2=10, y2=90)
            await call("long_press", x=4, y=5)
            await call("type_text", text="demo 1")
            await call("type_text", fail=True, text="x; echo bad")
            await call("press_key", key="BACK")
            await call("press_key", fail=True, key="POWER")
            self.assertIn("Settings", (await call("ui_tree"))[0].text)
            self.assertIn("ready", (await call("app_logcat", package="org.example.app", lines=30))[0].text)
            await call("app_logcat", fail=True, package="*", lines=30)
            await call("end_task")
            before = (folder / "trace").read_bytes()
            await call("screenshot", fail=True)
            self.assertEqual((folder / "trace").read_bytes(), before)
            trace = [json.loads(line) for line in before.splitlines()]
            for op in (["tap", "20", "30"], ["swipe", "10", "12", "10", "90", "350"],
                       ["swipe", "4", "5", "4", "5", "750"], ["text", "demo%s1"], ["keyevent", "KEYCODE_BACK"]):
                self.assertIn(["-s", "wifi-01", "shell", "input", *op], trace)
            for mode in ("debug", "diagnose", "test"):
                devices.write_text("wifi-01\tdevice")
                await call("begin_task", user_request=f"Please use scrcpy MCP tools to {mode} my app")
                await call("end_task")
