# Roadmap

## Implemented
- **Transparent PySide6 window (`mascotte.pyw`, `aspetto.py`)**: always-on-top frameless overlay with click-through polling (`WS_EX_TRANSPARENT`), manual dragging, persistent bottom-right anchor, and *Ctrl + mouse wheel* live scaling (default `2.25`, `0.5`–`8`).
- **Bubble & card layout (`ui/stile.css`, `ui/app.js`)**: Dracula theme and a single bubble: requests (permissions, multiple-choice questions) replace the two-line status pill and widen up to 420 px. The status pill is discreet by default (it opens while the mouse is over the mascot or the bubble); the corner button switches between discreet and always open. Requests always show up immediately.
- **No mascot jump (`ui/app.js`)**: fixed-size window with room reserved for the largest bubble, so bubble changes never resize or re-anchor it.
- **Idle bubble (`ui/app.js`)**: shows «SharClaude» and «nessuna sessione attiva» when no session is active, with the collapse button always available.
- **Default SharClaude sprite pack (`ui/skin/sharclaude.codex-pet.zip`)**: built-in Codex-compatible v1 sprite pack (8×9 grid of `192×208` cells) rendered on `<canvas>` at 8 FPS per state (with `prefers-reduced-motion` support), selectable alongside the SVG skin (`--pet svg`) and additional Codex pet packs in the tray *Mascotte* menu.
- **Codex pet pack compatibility (`pet.py`, `aspetto.py`)**: supports both v1 (9 rows) and v2 (11 rows, `spriteVersionNumber: 2`) sprite sheets with `192×208` cells, auto-fallback to SharClaude if a grid is invalid (syncing the tray checkmark), and listing both `.codex-pet.zip` archives and extracted pet folders (with `pet.json`) in the tray menu.
- **Click pill to focus window (`finestre.py`, `server.py`, `stato.py`, `hook.py`)**: process-ancestor lookup while the hook waits up to 0.5 s on the pipe, dead-handle detection and clearing, `ShowWindowAsync` restore, exclusion of the mascot's own windows, and `AttachConsole` / `GetConsoleWindow` / `GA_ROOTOWNER` fallback for Windows Terminal opened as the default terminal.
- **Questions from the bubble (`hook.py`, `server.py`, `stato.py`, `ui/app.js`)**: `AskUserQuestion` answered from the card like Coucou (one question at a time, multiple choice with *Fatto*, *Rispondi nel terminale*), 600 ms click guard re-armed for each question, answers validated by the hook against the questions asked and returned as documented `updatedInput.answers`.
- **Standalone hook scripts (`hooks_settings.py`, `install-hooks.ps1`, `uninstall-hooks.ps1`)**: idempotent install/uninstall of the 12 Claude Code hooks with timestamped backups, preserving unrelated hooks and settings.
- **Build & repository hygiene (`build.ps1`, `LICENSE`, `README.md`, `COMMANDS.md`)**: MIT license added (`LICENSE-COUCOU.txt` retained for adapted Coucou code/CSS), unused Qt modules/debug/locales pruned from `dist\SharClaude`, all docs aligned in English, no third-party pet assets or personal paths in tracked files.
- **macOS port (`canale.py`, `finestre_mac.py`, `mascotte_mac.py`, `install-hooks.sh`)**: Unix socket channel with single-instance lock and stale-socket recovery, non-activating always-on-top panel on all Spaces and above full-screen apps, click-through and dragging through AppKit, no Dock icon, app-level focus from the pill (ancestor walk from `LOCAL_PEERPID`, `open -a` fallback), shell hook scripts. Windows code paths unchanged (`finestre.py` now picks `finestre_win.py` or `finestre_mac.py`).

## Known Issues
- **Interrupted replies**: stopping Claude mid-reply sends no `Stop` event, so the mascot can stay on *working* until the next prompt or `SessionEnd`.

## Next Steps
Open work is tracked as GitHub issues: custom icon and sounds, Python-free `hook.exe`, idle bubble wording, *Always allow*, plan approval from the bubble, a mascot from the user's own image, and the live tests still missing (standalone exe on a PC without Python, focusing VS Code and multiple windows, two monitors, user-launched subagents).
