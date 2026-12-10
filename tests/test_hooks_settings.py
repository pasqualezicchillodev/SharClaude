"""Tests for installing and removing hooks on a temporary copy of settings.json."""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

from hooks_settings import EVENTI, disinstalla, installa


def nostro(evento):
    return f'"C:/py/pythonw.exe" "C:/progetti/mascotte-claude/hook.py" {evento}'


def settings_con_altri_hook():
    return {
        "model": "opus",
        "hooks": {
            "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "other-tool.exe"}]}],
        },
    }


def comandi(settings):
    return [h["command"] for gr in settings["hooks"].values() for g in gr for h in g["hooks"]]


def test_installa_aggiunge_tutti_gli_eventi_e_preserva_gli_altri():
    s = settings_con_altri_hook()
    installa(s, nostro)
    cmds = comandi(s)
    assert "other-tool.exe" in cmds and s["model"] == "opus"
    for e in EVENTI:
        assert nostro(e) in cmds
    assert s["hooks"]["PermissionRequest"][0]["hooks"][0]["timeout"] == 120
    # Repeating installa does not duplicate anything.
    prima = copy.deepcopy(s)
    installa(s, nostro)
    assert s == prima


def test_installa_alza_timeout_permission_request_esistente():
    s = {"hooks": {"PermissionRequest": [{"hooks": [{"type": "command", "command": nostro("PermissionRequest"), "timeout": 30}]}]}}
    installa(s, nostro)
    assert len(s["hooks"]["PermissionRequest"]) == 1
    assert s["hooks"]["PermissionRequest"][0]["hooks"][0]["timeout"] == 120


def test_disinstalla_toglie_solo_i_nostri_e_pulisce_chiavi_vuote():
    originale = settings_con_altri_hook()
    s = copy.deepcopy(originale)
    installa(s, nostro)
    disinstalla(s)
    assert s == originale


def test_disinstalla_su_settings_vuoti():
    s = {"hooks": {}}
    installa(s, nostro)
    assert len(comandi(s)) == len(EVENTI)
    disinstalla(s)
    assert s == {"hooks": {}}


def test_script_completo_su_file_di_prova(tmp_path):
    f = tmp_path / "settings.json"
    originale = settings_con_altri_hook()
    f.write_text(json.dumps(originale), encoding="utf-8")
    script = str(Path(__file__).resolve().parent.parent / "hooks_settings.py")
    for azione in ("install", "uninstall"):
        subprocess.run([sys.executable, script, azione, "--settings", str(f)], check=True, capture_output=True, env=os.environ)
    assert json.loads(f.read_text(encoding="utf-8")) == originale
    assert len(list(tmp_path.glob("settings.json.bak-mascotte-*"))) >= 2


def test_reinstallare_dopo_la_rinomina_aggiorna_il_percorso_senza_duplicare():
    s = {"hooks": {}}
    installa(s, comando_per=nostro)  # hook installati dalla cartella vecchia, mascotte-claude
    nuovo = lambda e: f'"C:/py/pythonw.exe" "C:/progetti/SharClaude/hook.py" {e}'
    installa(s, comando_per=nuovo)
    assert sorted(comandi(s)) == sorted(nuovo(e) for e in EVENTI)
