# Roadmap

## Implemented
- **Transparent PySide6 window (`mascotte.pyw`, `aspetto.py`)**: always-on-top frameless overlay with click-through polling (`WS_EX_TRANSPARENT`), manual dragging, persistent bottom-right anchor, and *Ctrl + mouse wheel* live scaling (default `2.25`, `0.5`–`8`).
- **Bubble & card layout (`ui/stile.css`, `ui/app.js`)**: Dracula theme and a single bubble: requests (permissions, multiple-choice questions) replace the two-line status pill and widen up to 420 px. The status pill is discreet by default (it opens while the mouse is over the mascot or the bubble); the corner button switches between discreet and always open. Requests always show up immediately.
- **Idle bubble (`ui/app.js`)**: shows «Claudio» and «nessuna sessione attiva» when no session is active, with the collapse button always available.
- **Default Claudio sprite pack (`ui/skin/claudio.codex-pet.zip`)**: built-in Codex-compatible v1 sprite pack (8×9 grid of `192×208` cells) rendered on `<canvas>` at 8 FPS per state (with `prefers-reduced-motion` support), selectable alongside the SVG skin (`--pet svg`) and additional Codex pet packs in the tray *Mascotte* menu.
- **Codex pet pack compatibility (`pet.py`, `aspetto.py`)**: supports both v1 (9 rows) and v2 (11 rows, `spriteVersionNumber: 2`) sprite sheets with `192×208` cells, auto-fallback to Claudio if a grid is invalid (syncing the tray checkmark), and listing both `.codex-pet.zip` archives and extracted pet folders (with `pet.json`) in the tray menu.
- **Click pill to focus window (`finestre.py`, `server.py`, `stato.py`, `hook.py`)**: process-ancestor lookup while the hook waits up to 0.5 s on the pipe, dead-handle detection and clearing, `ShowWindowAsync` restore, exclusion of the mascot's own windows, and `AttachConsole` / `GetConsoleWindow` / `GA_ROOTOWNER` fallback for Windows Terminal opened as the default terminal.
- **Questions from the bubble (`hook.py`, `server.py`, `stato.py`, `ui/app.js`)**: `AskUserQuestion` answered from the card like Coucou (one question at a time, multiple choice with *Fatto*, *Rispondi nel terminale*), 600 ms click guard re-armed for each question, answers validated by the hook against the questions asked and returned as documented `updatedInput.answers`.
- **Standalone hook scripts (`hooks_settings.py`, `install-hooks.ps1`, `uninstall-hooks.ps1`)**: idempotent install/uninstall of the 12 Claude Code hooks with timestamped backups, preserving unrelated hooks and settings.
- **Build & repository hygiene (`build.ps1`, `LICENSE`, `README.md`, `COMMANDS.md`)**: MIT license added (`LICENSE-COUCOU.txt` retained for adapted Coucou code/CSS), unused Qt modules/debug/locales pruned from `dist\Claudio`, all docs aligned in English, no third-party pet assets or personal paths in tracked files.

## Next Steps
0. **Fix the mascot jump**: for a few milliseconds, when the bubble switches (pill ↔ request card, collapse/expand) and during some other animations, Claudio's image appears in another position before settling back. Likely cause: the window is resized and re-anchored bottom-right after the content changes size (`dimensiona()` in `ui/app.js` → `Ponte.dimensione()` in `mascotte.pyw`), so for a frame the page is drawn with the old window geometry.
1. **Release decisions & publishing**:
   - Confirm final app name, custom icon, and optional sounds (deciding whether to rename internal `mascotte-claude` identifiers, app data folder, pipe name, and hook matching).
   - Decide whether to include `ui/skin/claudio.codex-pet.zip` (generated from a Gemini image) in the public repository and release binary.
   - Confirm idle bubble wording/behavior.
   - Optional Python-free `hook.exe` (depends on final internal name for `hooks_settings.py` matching).
   - Create initial git commit and publish GitHub repository/release.
2. **Custom user appearance**: allow users to load their own custom image as a mascot skin.
3. **Open interaction decisions**:
   - Plan approval (`ExitPlanMode`) from the bubble: Coucou does not offer it and the docs do not say what `updatedInput` must hold or how to choose the next permission mode; needs a live test with Claude Code first.
   - *Always allow*: the docs allow echoing one of the `permission_suggestions` as `updatedPermissions`, but Coucou leaves it out until a list of remembered rules exists to review them.
