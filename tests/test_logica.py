"""Test della logica pura: preparazione del payload, risposta al permesso, stati delle sessioni."""
import json

from hook import MAX_CAMPO, prepara, risposta
from stato import Sessioni, obiettivo

PERMESSO = {"hook_event_name": "PermissionRequest", "tool_name": "Bash", "tool_input": {"command": "ls"}}


def test_risposta_consenti_e_nega_nel_formato_documentato():
    assert json.loads(risposta(PERMESSO, "allow")) == {
        "hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {"behavior": "allow"}}
    }
    nega = json.loads(risposta(PERMESSO, "deny\n"))
    assert nega["hookSpecificOutput"]["decision"]["behavior"] == "deny"
    assert nega["hookSpecificOutput"]["decision"]["message"]


def test_senza_clic_nessuna_decisione():
    for non_clic in (None, "", "ask", "maybe", '{"behavior":"allow"}'):
        assert risposta(PERMESSO, non_clic) is None


def test_mai_decisioni_fuori_da_permission_request():
    for evento in ("PreToolUse", "PostToolUse", "Stop", "Notification", ""):
        assert risposta({"hook_event_name": evento, "tool_name": "Bash"}, "allow") is None
    # Questi strumenti vogliono updatedInput: si risponde nel terminale.
    for strumento in ("AskUserQuestion", "ExitPlanMode"):
        assert risposta({"hook_event_name": "PermissionRequest", "tool_name": strumento}, "allow") is None


def test_prepara_scarta_tronca_e_accetta_il_bom():
    raw = json.dumps({"tool_response": "x", "transcript_path": "p", "tool_input": {"content": "a" * 5000}, "cwd": "C:/x"})
    dati = prepara(b"\xef\xbb\xbf" + raw.encode(), "PreToolUse")
    assert dati["hook_event_name"] == "PreToolUse"
    assert "tool_response" not in dati and "transcript_path" not in dati
    assert len(dati["tool_input"]["content"]) == MAX_CAMPO + 1
    assert prepara(b"non json") is None
    assert prepara(b"[1,2]") is None


def test_obiettivo():
    assert obiettivo("Bash", {"command": "  rm -rf build "}) == "Bash · rm -rf build"
    assert obiettivo("Edit", {"file_path": "a.py", "old_string": "x"}) == "Edit · a.py"
    assert obiettivo("Mistero", {}) == "Mistero"


def ev(nome, sid="s1", cwd=r"C:\Users\x\progetti\alfa", **altro):
    return {"hook_event_name": nome, "session_id": sid, "cwd": cwd, **altro}


def test_stati_di_una_sessione():
    s = Sessioni()
    passi = [
        (ev("SessionStart"), "pronto"),
        (ev("UserPromptSubmit"), "lavoro"),
        (ev("PreToolUse", tool_name="Bash"), "lavoro"),
        (ev("PermissionRequest", tool_name="Bash"), "attesa"),
        (ev("PostToolUseFailure", tool_name="Bash"), "errore"),
        (ev("Notification", message="Claude ti aspetta"), "attesa"),
        (ev("Stop"), "finito"),
        (ev("StopFailure", error="rate_limit"), "errore"),
    ]
    for i, (evento, atteso) in enumerate(passi):
        s.applica(evento, ora=i)
        assert s.riassunto(ora=i)["stato"] == atteso, evento
    s.applica(ev("PreToolUse", tool_name="Grep"), ora=10)
    assert s.riassunto(ora=10) == {"stato": "lavoro", "progetto": "alfa", "testo": "Grep", "altre": 0, "sessione": "s1"}
    s.applica(ev("SessionEnd"), ora=11)
    assert s.riassunto(ora=11)["stato"] == "pronto"


def test_piu_sessioni_mostra_quella_che_ti_aspetta():
    s = Sessioni()
    s.applica(ev("PermissionRequest", sid="a", cwd="C:/p/beta", tool_name="Bash"), ora=1)
    s.applica(ev("PreToolUse", sid="b", cwd="C:/p/gamma", tool_name="Read"), ora=2)
    r = s.riassunto(ora=2)
    assert (r["stato"], r["progetto"], r["altre"]) == ("attesa", "beta", 1)
    s.risolto("a", ora=3)
    assert s.riassunto(ora=3)["progetto"] == "beta"  # a parità di stato vince la più recente
    s.applica(ev("Stop", sid="a", cwd="C:/p/beta"), ora=4)
    assert s.riassunto(ora=4)["progetto"] == "gamma"


def test_sessioni_scadute_spariscono():
    s = Sessioni()
    s.applica(ev("Stop"), ora=0)
    assert s.riassunto(ora=4000)["stato"] == "pronto"


def test_comando_tagliato_non_si_decide_dalla_mascotte():
    lungo = "echo " + "x" * 2100 + "; rm -rf ~"
    dati = prepara(json.dumps({**PERMESSO, "tool_input": {"command": lungo}}).encode())
    assert dati["mascotte_tagliato"] is True
    assert risposta(dati, "allow") is None  # si risponde nel terminale
    assert "mascotte_tagliato" not in prepara(json.dumps(PERMESSO).encode())


def test_quando_si_risponde_nel_terminale_la_pill_lo_dice():
    s = Sessioni()
    s.applica(ev("PermissionRequest", tool_name="AskUserQuestion"), ora=1)
    assert s.riassunto(ora=1)["testo"] == "rispondi nel terminale"


def test_la_sessione_ricorda_la_sua_finestra():
    s = Sessioni()
    s.applica(ev("SessionStart", sid="a"), ora=1, finestra=77)
    s.applica(ev("PreToolUse", sid="a", tool_name="Read"), ora=2)  # None = non cercata: resta 77
    assert s.finestra("a") == 77 and s.finestra("nessuna") == 0
    s.applica(ev("PreToolUse", sid="a", tool_name="Read"), ora=2.5, finestra=0)  # 0 = chiusa e non ritrovata
    assert s.finestra("a") == 0
    s.applica(ev("PermissionRequest", sid="b", tool_name="Bash"), ora=3)
    assert s.riassunto(ora=3)["sessione"] == "b"  # la pill mostra b: il clic porta avanti b
    s.applica(ev("SessionEnd", sid="b"), ora=4)
    s.applica(ev("SessionEnd", sid="a"), ora=4)
    assert s.riassunto(ora=4)["sessione"] == ""  # bolla di riposo: il clic non fa niente
