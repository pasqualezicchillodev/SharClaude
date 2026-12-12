# SharClaude — Desktop Mascot for Claude Code

A small always-on-top desktop mascot for Windows 11 (and macOS, see [macOS](#macos)) that tracks your Claude Code sessions (terminal and VS Code) and lets you approve or deny permission prompts and answer Claude's multiple-choice questions with a single click, inspired by [Coucou](https://github.com/Louis-CFM/coucou). Nothing more, nothing less.

- **Session states**: ready, working (showing the active tool), waiting for input, done, and error. With multiple active sessions, it surfaces the one needing attention first, displaying its project folder name and how many other sessions are running (`+2`).
- **Permission prompts**: shows a card with the tool name, full command (scrollable if long), and *Nega* / *Consenti* (Deny / Allow) buttons. If you do not click within ~110 seconds, the card disappears and Claude Code falls back to prompting in the terminal.
- **Questions (`AskUserQuestion`)**: the same card shows Claude's questions one at a time, with each option as a button (hover for its description). A click answers a single-choice question; for a multiple-choice question pick the options, then *Fatto* (Done). *Rispondi nel terminale* (Answer in the terminal) hands the question back to the terminal, for example to type your own answer. The same ~110-second limit applies.
- **Terminal only**: plan approvals (`ExitPlanMode`), questions the card cannot show as buttons (fewer than two options, repeated question text or option labels), and requests with any field longer than 2000 characters stay in the terminal (the pill says «rispondi nel terminale»).
- **Transparent window**: always on top with no taskbar entry; only the mascot, status pill, and permission card are drawn, each with its own dark Dracula background. Clicks on empty space pass straight through to windows underneath. Drag the mascot to reposition it—your position is remembered across restarts.
- **Discreet status bubble**: by default the status pill stays hidden and opens while the mouse is over the mascot or the bubble. The circular button on the corner of the mascot switches between discreet and always open. Permission requests and questions always appear immediately, in the same bubble. When no sessions are active (e.g. on startup), the pill displays «SharClaude» and «nessuna sessione attiva».
- **Click the pill to focus**: clicking the status pill brings the active session's window (Windows Terminal, classic console, or VS Code) to the foreground, restoring it if minimized.
- **Live scaling**: hold *Ctrl + mouse wheel* over the mascot to resize in 10% steps (`0.5` to `8`, default `2.25`); your scale is saved automatically without changing card/pill text size.
- **System tray menu**: *Mascotte* (switch live between SharClaude, the other built-in skins, and your own pet packs in `Documents\mascotte-skins`), *Dimensione predefinita* (reset scale), and *Esci* (quit).

## Requirements & Running

Windows 11, Python 3.12, **PySide6** (includes Qt WebEngine), and **Pillow**.

```powershell
git clone https://github.com/pasqualezicchillodev/SharClaude.git
cd SharClaude
pip install -r requirements.txt
.\install-hooks.ps1
```

Launch without a console window (double-click `mascotte.pyw`, or run):

```powershell
pythonw mascotte.pyw
```

If an instance is already running, a second launch exits cleanly. Under `pythonw`, logs are written to `%LOCALAPPDATA%\SharClaude\mascotte.log`. See [COMMANDS.md](COMMANDS.md) for all PowerShell and Git Bash commands.

### Standalone Executable

`build.ps1` packages the mascot with PyInstaller (`pip install pyinstaller`) into `dist\SharClaude\SharClaude.exe` alongside `LICENSE` and `LICENSE-COUCOU.txt`, so the UI runs without needing a system Python installation for the GUI. Claude Code hooks still invoke Python and `hook.py` via `install-hooks.ps1`. `build/` and `dist/` are excluded from git.

```powershell
.\build.ps1
```

## macOS

The same app runs on macOS (tested on macOS 27 on Apple silicon with Python 3.14 and PySide6 6.12.1). From the repository folder, in a virtual environment:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./install-hooks.sh
.venv/bin/python mascotte.pyw &
```

`requirements.txt` adds `pyobjc-framework-Cocoa` and `pyobjc-framework-Quartz` on macOS only. `install-hooks.sh` / `uninstall-hooks.sh` edit `~/.claude/settings.json` exactly like the PowerShell scripts (same backup, same 12 hooks); the hook command uses the project's `.venv` Python if there is one, otherwise `python3` (override with `PYTHON=...`). If you move the folder or recreate the virtual environment, run `./install-hooks.sh` again.

What differs from Windows:

- **Window**: a non-activating panel at status-window level, on every Space and above full-screen apps; no Dock icon and no Cmd+Tab entry. The tray menu becomes an icon in the menu bar. Clicking the card never takes keyboard focus from the terminal. Click-through uses `NSWindow.ignoresMouseEvents`, toggled with the same 80 ms polling.
- **Channel**: a Unix socket in `~/Library/Application Support/SharClaude` (folder `0700`, key and socket `0600`) instead of the named pipe. A file lock keeps a single instance and lets a new start replace the socket left behind by a crash.
- **Click the pill**: brings the session's **app** to the front (Terminal, iTerm2, VS Code, Ghostty, WezTerm, Warp…), not a specific window or tab. The app is found by walking up from the hook's process (PID from the socket, `LOCAL_PEERPID`) to the first app with a Dock icon; iTerm2 sessions are recognised from its `iTermServer` process. If macOS ignores the activation request, it retries with `open -a`, but only while the app still has a window (otherwise `open` would make Terminal open a new one).
- **Answering in the terminal**: Claude Code leaves the hook running when you answer a request in the terminal, so the server closes the card itself when the same session reports the tool's result (`PostToolUse`), the end of the turn (`Stop`), a new prompt or `SessionEnd`. On Windows the card still closes when Claude Code ends the hook, as before.
- **Data and logs**: `~/Library/Application Support/SharClaude` (`aspetto.json`, `posizione.json`, `chiave`; `mascotte.log` when started without a terminal). Pet packs: `~/Documents/mascotte-skins`.

macOS limitations:

- Sessions inside `tmux` or `screen` are not linked to an app: their process chain ends in the multiplexer's server, so the pill cannot focus them.
- No `.app` bundle or signed build yet: run it from source. Starting it at login needs a login item or a LaunchAgent that runs `.venv/bin/python mascotte.pyw`.
- No permission is needed for the mascot itself. Screen Recording, Accessibility or Automation are not used.

## Installing Hooks

Hooks let Claude Code notify the mascot of session events. `install-hooks.ps1` adds the mascot's 12 hook entries to `%USERPROFILE%\.claude\settings.json`, and `uninstall-hooks.ps1` removes only those entries. Both scripts create a timestamped backup (`settings.json.bak-mascotte-<timestamp>`) before editing and leave all unrelated hooks and settings untouched.

```powershell
.\install-hooks.ps1      # add mascot hooks
.\uninstall-hooks.ps1    # remove mascot hooks
```

Restart any open Claude Code sessions afterward, as hooks are only loaded at startup.

Notes:

- Do not run another UI hook on `PermissionRequest` at the same time—competing `PermissionRequest` hooks race to answer Claude Code.
- Hooks invoke `pythonw.exe` using the full paths to the Python interpreter and this repository folder; if you move the folder, re-run `.\install-hooks.ps1`.

## Customizing Appearance

The default mascot is **SharClaude**, a purple shark bundled as a Codex-compatible v1 sprite pack (`ui/skin/sharclaude.codex-pet.zip`): a 9-row `192×208` sprite grid rendered on `<canvas>` at 8 FPS per state (respects Windows *Reduce motion*). Two more sprite packs are bundled in the same folder and listed in the tray menu: **SharClaude CyberDev** (`sharclaude-cyberdev.codex-pet.zip`) and **SharClaude Mecha** (`sharclaude-mecha.codex-pet.zip`). An alternative vector skin lives in `ui/skin/mascotte.svg` (animated via `ui/skin/skin.css` with expression groups `.espr-pronto`, `.espr-lavoro`, `.espr-attesa`, `.espr-finito`, `.espr-errore`).

### Adding Your Own Skins

1. In the tray icon menu, choose *Mascotte → Apri la cartella delle tue skin* (Open your skins folder). It opens `Documents\mascotte-skins` in your user folder (`~/Documents/mascotte-skins` on macOS), creating it if it does not exist.
2. Put your `.codex-pet.zip` file there, or an extracted pet folder containing `pet.json`.
3. Open the *Mascotte* menu again and pick it: no restart needed.

Do not add your skins to `ui/skin`: that folder is part of the repository and holds only the bundled ones. If a pack of yours has the same file name as a bundled one, the menu shows yours.

### Codex Pet Packs (Sprite Sheets)

The mascot is compatible with Codex pets: any Codex pet pack (`.codex-pet.zip` archive or extracted folder containing `pet.json`) works as is, in both sprite sheet formats, v1 (8 columns × 9 rows of `192×208` cells) and v2 (11 rows, `spriteVersionNumber: 2` in `pet.json`). Many pets depict third-party characters: keep them for personal use only (for example in `Documents\mascotte-skins`) and never commit them to the repository.

- **Tray menu**: lists the bundled packs, then the `.codex-pet.zip` files and extracted folders (with `pet.json`) found in `Documents\mascotte-skins`.
- **CLI**: `pythonw mascotte.pyw --pet <zip-or-folder>`, `--pet svg`, or `--pet sharclaude`.

Your choice persists in `%LOCALAPPDATA%\SharClaude\aspetto.json`. State-to-row mapping in `pet.py`: ready → row 0 (idle), working → row 7, waiting → row 3 (wave), done → row 4 (jump, once), error → row 5 (once). Rows 9–10 in v2 (gaze directions) are unused.

## How It Works

- `hook.py` is invoked by Claude Code on each hook event, reads JSON from stdin, and forwards it over a Windows named pipe (`canale.py`). Only `PermissionRequest` waits for a user click; for `AskUserQuestion` the hook answers `allow` with `updatedInput` holding the original `questions` plus an `answers` map (question text → option label, multiple choices joined with `, `), the format documented in the [hooks reference](https://code.claude.com/docs/en/hooks), and only after checking that the answers match the questions asked; all other events wait up to 0.5 s for the app to close the connection (just a few milliseconds in practice). If the mascot app is not running, `hook.py` exits immediately with code `0` and no output so Claude Code continues uninterrupted.
- The named pipe is secured with a random 32-byte key stored in `%LOCALAPPDATA%\SharClaude\chiave` (`multiprocessing.connection` mutual auth).
- `server.py` manages session state (`stato.py`) and the permission request queue. `mascotte.pyw` hosts the transparent PySide6 / Qt WebEngine window and exposes Python slots to `ui/app.js` via `QWebChannel` (`ponte`); `aspetto.py` handles preferences, scale clamping, and hit-testing.
- **Session window lookup (`finestre.py`)**: on a session's first event, the server reads the hook client PID from the pipe and walks its ancestor processes up to `explorer.exe` to find the first visible top-level window (VS Code, directly launched Windows Terminal, or classic console). If no ancestor owns a visible window—for example when Windows Terminal is launched as the default terminal from a shortcut—it falls back to attaching briefly to an ancestor's console (`AttachConsole` / `GetConsoleWindow` / `GetAncestor(GA_ROOTOWNER)`) to locate the hosting terminal window.
- **Fixed-size window**: the window already reserves room for the largest bubble, so opening, closing or switching the bubble never resizes it (a resize used to draw the mascot in the wrong place for one frame). It is resized only when the mascot scale changes or an unusually tall request arrives; the empty area is click-through.
- **Click-through**: `ui/app.js` reports the bounding rectangles of the mascot, pill, and card; every 80 ms Python checks the cursor position and toggles `WS_EX_TRANSPARENT`.

## Tests

```powershell
pip install pytest
python -m pytest -q
```

The same command runs on macOS (`.venv/bin/python -m pytest -q`). Windows-only tests (`tests/test_finestre.py`) are skipped on macOS and macOS-only tests (`tests/test_finestre_mac.py`, `tests/test_canale_mac.py`) are skipped on Windows.

Tests exercise permission responses, question answers, timeouts, missing app fallback, session state transitions, pet pack loading, window lookup, and hook installation on temporary files—never touching your running app or real Claude Code settings.

## Known Limitations

- Free-text answers to questions (the terminal's *Other* option) are not available in the card, because the mascot window never takes keyboard focus: use *Rispondi nel terminale*.
- There is up to an ~80 ms delay before the window becomes clickable after the cursor enters an active region; an extremely fast click may pass through.
- Idle usage is roughly 3–6% of one CPU core and ~150 MB RAM because Qt WebEngine repaints the transparent window on animation frames.
- Stale sessions expire after 1 hour of inactivity, cleaned up when the next event arrives.
- Each hook event incurs ~0.1 s of Python startup overhead.
- When multiple Windows Terminal or VS Code windows belong to the same process, clicking the pill raises the top-most window rather than a specific tab or secondary window.
- **Interrupted replies**: if you stop Claude mid-reply (Esc), Claude Code sends no `Stop` event, so the mascot can stay on *working* until the next prompt or until the session ends.
- **Updating from `mascotte-claude`**: the app data folder moved from `%LOCALAPPDATA%\mascotte-claude` to `%LOCALAPPDATA%\SharClaude`; it is moved automatically on the first start with the mascot closed. Run `install-hooks.ps1` again after moving the repository folder: it updates the existing hooks' path.

## License & Attributions

This project is licensed under the **MIT License** — see [LICENSE](LICENSE).

Hook relay logic (`hook.py`), target field extraction (`stato.py`), and the base bubble/card/button CSS (`ui/stile.css`) are adapted from [Coucou](https://github.com/Louis-CFM/coucou) (MIT License, Copyright © 2026 Louis Raillé — see [LICENSE-COUCOU.txt](LICENSE-COUCOU.txt), also copied next to the built executable). Coucou's name, character, icons, and sounds are not used.

The SVG skin (`ui/skin/mascotte.svg`) is an original placeholder. The default SharClaude sprite pack artwork (`ui/skin/sharclaude.codex-pet.zip`) was generated from a Gemini image and is distributed with the project.
