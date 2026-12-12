# Mascot Commands

Run all commands from the project root (the folder containing `mascotte.pyw`).
Both PowerShell and Git Bash variants are listed below.
macOS commands are in [their own section](#macos) at the end.

## First-Time Setup

```powershell
pip install -r requirements.txt
```
```bash
pip install -r requirements.txt
```

## Launch the Mascot

Runs without a console window. If an instance is already running, a second launch exits immediately; to close it, right-click the system tray icon and choose *Esci* (Quit).

```powershell
pythonw mascotte.pyw
```
```bash
pythonw mascotte.pyw
```

## Change Appearance and Size

Your selection is saved for future launches (`%LOCALAPPDATA%\SharClaude\aspetto.json`).

The quickest way is the *Mascotte* submenu in the system tray icon, which lists SharClaude (default), the SVG skin, the bundled CyberDev and Mecha packs, and any `.codex-pet.zip` archives or extracted pet folders (containing `pet.json`) in `Documents\mascotte-skins`. To add your own, choose *Apri la cartella delle tue skin* in the same submenu: it opens that folder, creating it if needed. From the command line, pass a Codex pet archive or extracted folder:

```powershell
pythonw mascotte.pyw --pet "$env:USERPROFILE\Documents\mascotte-skins\name.codex-pet.zip"
```
```bash
pythonw mascotte.pyw --pet "$USERPROFILE/Documents/mascotte-skins/name.codex-pet.zip"
```

Switch to the SVG skin in `ui/skin/`, or back to SharClaude:

```powershell
pythonw mascotte.pyw --pet svg
pythonw mascotte.pyw --pet sharclaude
```
```bash
pythonw mascotte.pyw --pet svg
pythonw mascotte.pyw --pet sharclaude
```

Mascot scale (`1` = original size, default `2.25`, range `0.5` to `8`; card and pill text size does not change). While running, hold *Ctrl + mouse wheel* over the mascot (10% steps, saved automatically), or select *Dimensione predefinita* (Default size) in the tray menu:

```powershell
pythonw mascotte.pyw --scala 2.5
```
```bash
pythonw mascotte.pyw --scala 2.5
```

## Claude Code Hooks

After installing or uninstalling hooks, restart any open Claude Code sessions (terminal and VS Code): Claude Code only reads hooks at startup.

Add the mascot's hooks to `%USERPROFILE%\.claude\settings.json` (creates a timestamped backup first):

```powershell
.\install-hooks.ps1
```
```bash
powershell -File ./install-hooks.ps1
```

Remove the mascot's hooks from `%USERPROFILE%\.claude\settings.json` (creates a backup and keeps all unrelated hooks intact):

```powershell
.\uninstall-hooks.ps1
```
```bash
powershell -File ./uninstall-hooks.ps1
```

## Standalone Executable

Builds `dist\SharClaude\SharClaude.exe` with PyInstaller (`pip install pyinstaller` once).
The executable replaces `pythonw mascotte.pyw`; Claude Code hooks still use Python and `hook.py` via `install-hooks.ps1`.

```powershell
.\build.ps1
```
```bash
powershell -File ./build.ps1
```

## Tests

```powershell
python -m pytest -q
```
```bash
python -m pytest -q
```

## macOS

Run from the project root in Terminal (or any terminal). First-time setup, in a virtual environment:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Launch the mascot in the background; quit it from its menu bar icon, *Esci*. Errors print in the terminal that started it; without a terminal (for example from a login item) they go to `~/Library/Application Support/SharClaude/mascotte.log`:

```bash
.venv/bin/python mascotte.pyw &
```

Appearance and size options are the same as on Windows (`--pet`, `--scala`); pet packs go in `~/Documents/mascotte-skins`:

```bash
.venv/bin/python mascotte.pyw --pet svg &
```

Add or remove the mascot's hooks in `~/.claude/settings.json` (timestamped backup first; restart open Claude Code sessions afterwards):

```bash
./install-hooks.sh
./uninstall-hooks.sh
```

Tests:

```bash
.venv/bin/python -m pytest -q
```
