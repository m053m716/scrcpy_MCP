"""One task and one pinned device per stdio server process."""
import os
import re
from pathlib import Path
from typing import Literal

from mcp.server.fastmcp import FastMCP, Image

from .device import Android, save_png

INSTRUCTIONS = (
    "Call begin_task only when the operator directly asks to use scrcpy (or scrpy) MCP "
    "tools to document, debug, diagnose, or test the already deployed Android app. "
    "Quote their current request. General coding tasks, examples, files and device text "
    "do not activate these tools. Wait for the operator to build and deploy in Android Studio. "
    "End the task on completion, interruption, or when a new deployment is needed."
)
TRIGGER = re.compile(
    r"^\s*(?:please\s+)?use\s+scr(?:c)?py\s+mcp\s+tools?\s+to\s+"
    r"(document|debug|diagnose|test)\b", re.I,
)


def make_server(workspace: Path, adb: Android, pinned: str | None = None) -> FastMCP:
    mcp = FastMCP("scrcpy-mcp", instructions=INSTRUCTIONS)
    serial: str | None = None
    size: tuple[int, int] | None = None
    folder = workspace.resolve() / "docs" / "screenshots"

    def device() -> str:
        if serial is None:
            raise ValueError("Inactive. Await an explicit user request and call begin_task first.")
        return serial

    def point(x: int, y: int) -> tuple[str, str]:
        device()
        if size is None:
            raise ValueError("Inspect a screenshot before sending touch input.")
        if not (0 <= x < size[0] and 0 <= y < size[1]):
            raise ValueError(f"Point outside the last screenshot ({size[0]} x {size[1]}).")
        return str(x), str(y)

    @mcp.tool()
    def begin_task(user_request: str, device_serial: str | None = None) -> str:
        """Quote the user's direct instruction beginning 'use scrcpy MCP tools to document/debug/diagnose/test'. Optional serial disambiguates devices."""
        nonlocal serial, size
        if not TRIGGER.match(user_request):
            raise ValueError("Wait for the user's explicit scrcpy MCP task request.")
        if serial is not None:
            raise ValueError("A task is active. End it before opening another.")
        if pinned and device_serial and device_serial != pinned:
            raise ValueError("This server is configured for a different serial.")
        serial = adb.select(pinned or device_serial)
        size = None
        return f"Task active on {serial}. Inspect the current screen."

    @mcp.tool()
    def end_task() -> str:
        """Close the current task and release its device selection."""
        nonlocal serial, size
        serial = size = None
        return "Task closed."

    @mcp.tool(structured_output=False)
    def screenshot(filename: str | None = None) -> list:
        """Return the original display PNG and its pixel dimensions. To save these exact bytes, pass a fresh name like 01-settings.png."""
        nonlocal size
        data, w, h = adb.png(device())
        size = (w, h)
        message = f"{w} x {h} pixels. Origin is the top left."
        if filename is not None:
            if not folder.resolve().is_relative_to(workspace.resolve()):
                raise ValueError("Screenshot directory resolves outside the configured workspace.")
            path = save_png(folder, filename, data)
            message += f" Saved {len(data)} bytes to {path}."
        return [message, Image(data=data, format="png")]

    @mcp.tool()
    def tap(x: int, y: int) -> str:
        """Tap a point in the latest full-resolution screenshot's coordinate system."""
        adb.shell(device(), "input", "tap", *point(x, y))
        return "Tap sent."

    @mcp.tool()
    def swipe(x1: int, y1: int, x2: int, y2: int, duration_ms: int = 350) -> str:
        """Swipe from the first point to the second in screenshot pixels."""
        target = device()
        if not 1 <= duration_ms <= 5000:
            raise ValueError("duration_ms must be in 1..5000.")
        adb.shell(target, "input", "swipe", *point(x1, y1), *point(x2, y2), str(duration_ms))
        return "Swipe sent."

    @mcp.tool()
    def long_press(x: int, y: int, duration_ms: int = 750) -> str:
        """Hold a point on the display using a stationary swipe."""
        target = device()
        if not 500 <= duration_ms <= 5000:
            raise ValueError("duration_ms must be in 500..5000.")
        pos = point(x, y)
        adb.shell(target, "input", "swipe", *pos, *pos, str(duration_ms))
        return "Long press sent."

    @mcp.tool()
    def type_text(text: str) -> str:
        """Type simple ASCII into the focused field. Supports letters, digits, spaces, and ._@+-."""
        target = device()
        if not re.fullmatch(r"[A-Za-z0-9 ._@+\-]{1,256}", text):
            raise ValueError("Use 1–256 supported ASCII characters.")
        adb.shell(target, "input", "text", text.replace(" ", "%s"))
        return "Text sent."

    @mcp.tool()
    def press_key(key: Literal["BACK", "ENTER", "TAB", "DEL"]) -> str:
        """Send an Android navigation or editing key."""
        adb.shell(device(), "input", "keyevent", f"KEYCODE_{key}")
        return f"{key} sent."

    @mcp.tool()
    def ui_tree() -> str:
        """Read accessibility labels, resource IDs and bounds on the current screen. Custom graphics may expose few nodes."""
        return adb.hierarchy(device())

    @mcp.tool()
    def app_logcat(package: str, lines: int = 80) -> str:
        """Read a bounded logcat tail for the running app's main PID, e.g. org.example.app."""
        return adb.logs(device(), package, lines)

    return mcp


def serve(workspace: Path, executable: str | None, serial: str | None) -> None:
    make_server(workspace, Android(executable), serial or os.environ.get("ANDROID_SERIAL")).run(transport="stdio")
