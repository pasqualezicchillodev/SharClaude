#!/bin/sh
# macOS: remove the mascot's hooks from ~/.claude/settings.json.
# Saves a timestamped backup first (settings.json.bak-mascotte-<timestamp>); unrelated hooks and settings stay untouched.
# Usage: ./uninstall-hooks.sh            (or: ./uninstall-hooks.sh --settings <other file>)
# Uses the project's .venv Python if there is one, otherwise python3 (override with PYTHON=...).
set -e
QUI="$(cd "$(dirname "$0")" && pwd)"
if [ -z "$PYTHON" ]; then
    if [ -x "$QUI/.venv/bin/python" ]; then PYTHON="$QUI/.venv/bin/python"; else PYTHON=python3; fi
fi
"$PYTHON" "$QUI/hooks_settings.py" uninstall "$@"
echo 'Restart open Claude Code sessions: hooks are only loaded at startup.'
