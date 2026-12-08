# scrcpy_MCP #  

Operate the already-deployed Android app from a local Codex or VS Code agent. Inspect the display, send touch gestures, and save screenshots directly into the app repository. You keep using Android Studio to build, deploy and launch. You can watch the same device in a scrcpy window.

## Windows quick start

Use Python 3.11 or newer. Extract the archive and open PowerShell in the folder containing `pyproject.toml`. Install the package in its own environment. Keep the extracted source in place when using editable mode.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,test]"
```

Change to your **Android app repository** while that environment is active. The launcher registers the MCP server with local Codex and VS Code, copies the agent skill into the project, and opens the editor.

```powershell
cd C:\path\to\your-android-app
scrcpy-mcp-vscode .
```

If you prefer to skip activation, call the executables in the MCP repository's `.venv\Scripts` directory by their full paths. Run `scrcpy-mcp configure .` for the same configuration without opening VS Code. Reopen the local agent session after configuring. For Codex, open a trusted project and check `/mcp`. For VS Code's built-in agent, use **MCP: List Servers**, select **scrcpy-mcp**, and start it if needed. Use a Windows-local editor/agent with your Windows SDK. A WSL or container host has its own interpreter and ADB environment.

### First run on the phone

1. Build, deploy and open the app in Android Studio. Leave it on the state you want documented or checked.
2. Confirm the phone is listed as `device` by `adb devices -l`. Android Studio's paired wireless debugging connection works for this, including while the phone's USB port is occupied by a peripheral. When multiple devices appear, include the desired serial in your request.
3. Send the local agent one of the following as a direct instruction.

> Use scrpy MCP tools to document the connection screen. Save a PNG of the current state and add it to the setup guide with a caption.

> Use scrcpy MCP tools to test the Settings button in the build I deployed. Capture before and after, tap once, and report which screen opened.

> Use scrcpy MCP tools to diagnose the blank plot in the running app. Inspect the screen and read the logcat tail for org.example.app.

Substitute the actual application ID for the example. The app's current screen is the starting point. The default output is `<app workspace>/docs/screenshots/`.

## Commands and workspace files

| Command | Effect |
| --- | --- |
| `scrcpy-mcp-vscode .` | Configure the current app workspace and open VS Code. |
| `scrcpy-mcp configure .` | Configure the same files without launching an editor or contacting the device. |
| `scrcpy-mcp serve` | Start the MCP stdio process. A client writes protocol messages on stdin and receives replies on stdout. Waiting quietly when run by hand is normal. |
| `scrcpy-mcp serve --workspace C:\src\app --serial SERIAL --adb C:\sdk\platform-tools\adb.exe` | Set the screenshot workspace, pin a device, and choose a specific ADB. |
| `scrcpy-mcp mirror` | Manually open your installed scrcpy executable. Run in a second terminal and close its window to finish. Accepts `--serial`, `--scrcpy`, and `--adb`. |

The launcher writes three project-local files.

- `.vscode/mcp.json` registers the server for the built-in VS Code agent.
- `.codex/config.toml` registers it for local Codex. Each config launches the absolute Python interpreter used during setup, with the app repository as the explicit workspace.
- `.agents/skills/scrcpy-mcp/SKILL.md` contains the agent workflow. Its source is packaged under `src/scrcpy_mcp/skills/`.

Existing unrelated settings are preserved, including JSONC comments in the VS Code configuration. Repeating setup is idempotent. If the same server name or skill already has different contents, the launcher prints the conflict before writing. Review and edit the existing entry if you move the environment or the app workspace. The generated editor entries contain machine-specific paths, so review before committing them to a shared repository.

## Device interaction

The MCP process uses your local Android SDK Platform Tools for input, screenshots and diagnostics. The optional mirror runs your own scrcpy executable with the selected serial. The agent can work with the mirror closed. Use the normal Android **default display**. A virtual display created by `scrcpy --new-display` has a separate coordinate space and is outside this version's scope.

| MCP tool | Use |
| --- | --- |
| `begin_task(user_request, device_serial?)` | Activate a task with the user's current instruction. Bind to the only device, the configured serial, or an explicitly selected serial. An ambiguous selection returns device IDs and states. |
| `screenshot(filename?)` | Return an original-resolution PNG with its dimensions. A fresh filename such as `01-settings.png` also saves the exact same bytes. Existing images are protected from overwrite. |
| `ui_tree()` | Read the Android accessibility hierarchy, including labels, resource IDs and bounding boxes. The temporary on-device XML file is removed after reading. |
| `tap(x,y)`, `long_press(x,y,duration_ms?)` | Tap or hold at a point on the default display. |
| `swipe(x1,y1,x2,y2,duration_ms?)` | Send a single-finger swipe. Use identical x values for vertical scrolling. |
| `type_text(text)`, `press_key(key)` | Type basic ASCII into the focused control or send BACK, ENTER, TAB or DEL. |
| `app_logcat(package,lines?)` | Read a bounded buffered log tail for the package's currently running main process. A process that already exited has no live PID to query. |
| `end_task()` | Clear the device binding and close the task. |

All coordinates are integer pixels in the PNG, measured from its top-left corner. A screenshot is required before coordinate input. Inspect a new screenshot after navigation or rotation. Some rendering surfaces expose few accessibility nodes, and Android can blank protected content in captures. A device or app may also restrict injected input.

### Task activation and trust

Server startup and tool discovery leave ADB idle. Device operations fail until `begin_task` receives a request beginning with “use scrcpy MCP tools to document/debug/diagnose/test” (one verb), including the spelling “scrpy”. “Please” and case differences are accepted. If the operator introduces the phrase with a preamble, the skill passes the direct instruction starting at “use”. The gate trusts the agent to quote the user's current message. MCP tool arguments do not authenticate who authored a phrase. Host tool approvals remain available when you want human enforcement.

The skill closes the task after use. Restarting the process also clears it. The agent must defer builds, deployment, pairing and app launch to the operator. The tool list contains only the operations above. Device commands are fixed argument lists, text entry is allowlisted, and every operation after selection targets the bound serial. Screenshot and UI/log results are returned to the MCP client and can enter that client's model context.

### Dependencies and source inspection

All server, device and launcher implementation is provided here. The runtime dependency is the official Python MCP SDK (`mcp==1.29.0`) and its normal dependencies. Pip installs these from your configured Python index. The repository includes no upstream Android MCP server, Node launcher, APK, or bundled binary. `scrcpy` is optional. Supply your existing Android Platform Tools. ADB lookup checks `--adb`, the `ADB` environment variable, Android SDK locations, PATH, and an adb executable beside scrcpy. To use a particular Android Studio SDK from a new PowerShell session, for example:

```powershell
$env:ADB = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
& $env:ADB devices -l
```

Ensure the editor/server process inherits those variables if you use overrides. For a persistent pin, add `--serial` and its value to the server's configured arguments or set `ANDROID_SERIAL`. Wireless connection ports and identifiers can change across pairing sessions.

## Verification and source map

From the extracted MCP repository with the environment active:

```powershell
python -m unittest discover -s tests -v
```

The stdio test uses the official SDK client and a fake ADB subprocess. It exercises inactive and active calls, both trigger spellings, multiple devices, gestures, UI XML, PID-filtered logs, filename rules, and exact PNG byte round-tripping. Other tests exercise configuration merges and the scrcpy command line. For a hardware check, deploy your app, ask for one named capture, verify it in `docs/screenshots/`, then ask for one labeled navigation action and confirm the resulting screen.

Read `device.py` for subprocess arguments and output handling, `server.py` for tools and task state, `workspace.py` for configuration writes and `cli.py` for entry points. They are under `src/scrcpy_mcp/`.

References: [Android Debug Bridge](https://developer.android.com/tools/adb), [scrcpy connection and serial selection](https://github.com/Genymobile/scrcpy/blob/master/doc/connection.md), [official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), [Codex MCP configuration](https://developers.openai.com/codex/mcp/), [VS Code MCP configuration](https://code.visualstudio.com/docs/copilot/customization/mcp-servers).
