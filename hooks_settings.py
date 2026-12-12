"""Install or remove the mascot's hooks in Claude Code's settings.json.

Usage (called by install-hooks.ps1 / uninstall-hooks.ps1, or install-hooks.sh /
uninstall-hooks.sh on macOS):
    python hooks_settings.py install   [--settings <file>]
    python hooks_settings.py uninstall [--settings <file>]

Before writing, always saves a backup: settings.json.bak-mascotte-<timestamp>.
Unrelated hooks and other settings are preserved untouched.
"""
import argparse
import json
import shutil
import sys
import time
from pathlib import Path

EVENTI = (
    "SessionStart", "SessionEnd", "UserPromptSubmit", "PreToolUse", "PostToolUse",
    "PostToolUseFailure", "PermissionRequest", "Notification", "Stop", "StopFailure",
    "SubagentStart", "SubagentStop",
)
QUI = Path(__file__).resolve().parent
SETTINGS = Path.home() / ".claude" / "settings.json"


def comando(evento: str) -> str:
    if sys.platform == "win32":
        # pythonw: avoid spawning a console window on every event (tests verify stdout works).
        python = Path(sys.executable).with_name("pythonw.exe")
    else:  # macOS: no console window to avoid, the same Python that runs this script
        python = Path(sys.executable)
    return f'"{python.as_posix()}" "{(QUI / "hook.py").as_posix()}" {evento}'


def e_nostro(cmd: str) -> bool:
    return ("sharclaude" in cmd.lower() or "mascotte-claude" in cmd) and "hook.py" in cmd


def installa(settings: dict, comando_per=comando) -> None:
    """Idempotently add the mascot's hooks for all events, keeping other hooks intact."""
    hooks = settings.setdefault("hooks", {})
    for evento in EVENTI:
        gruppi = hooks.setdefault(evento, [])
        presente = False
        for gruppo in gruppi:
            for h in gruppo.get("hooks", []):
                if e_nostro(h.get("command", "")):
                    presente = True
                    h["command"] = comando_per(evento)  # aggiorna il percorso se la cartella è cambiata
                    if evento == "PermissionRequest":
                        h["timeout"] = max(h.get("timeout", 0), 120)  # hook waits up to 110 s for a click
        if not presente:
            gruppi.append({"hooks": [{
                "type": "command",
                "command": comando_per(evento),
                "timeout": 120 if evento == "PermissionRequest" else 10,
            }]})


def disinstalla(settings: dict) -> None:
    """Remove only the mascot's hooks from settings['hooks'], keeping everything else intact."""
    hooks = settings.get("hooks", {})
    for evento in list(hooks):
        for gruppo in hooks[evento]:
            gruppo["hooks"] = [h for h in gruppo.get("hooks", []) if not e_nostro(h.get("command", ""))]
        hooks[evento] = [g for g in hooks[evento] if g.get("hooks")]
        if not hooks[evento]:
            del hooks[evento]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("azione", choices=("install", "uninstall"))
    parser.add_argument("--settings", type=Path, default=SETTINGS)
    args = parser.parse_args()

    settings = json.loads(args.settings.read_text(encoding="utf-8")) if args.settings.exists() else {}
    if args.settings.exists():
        copia = args.settings.with_name(
            f"{args.settings.name}.bak-mascotte-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() // 1000 % 1000000:06d}"
        )
        shutil.copy2(args.settings, copia)
        print(f"Backup saved: {copia}")

    if args.azione == "install":
        installa(settings)
    else:
        disinstalla(settings)

    args.settings.parent.mkdir(parents=True, exist_ok=True)
    args.settings.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Done: {args.azione} in {args.settings}")


if __name__ == "__main__":
    main()
