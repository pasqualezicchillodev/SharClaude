"""Test end-to-end: hook.py lanciato come lo lancia Claude Code, contro il server senza finestra."""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from server import Server

HOOK = str(Path(__file__).resolve().parent.parent / "hook.py")
WINDOWS = sys.platform == "win32"
PYTHONW = str(Path(sys.executable).with_name("pythonw.exe"))
# Un canale su cui non ascolta nessuno: l'app è chiusa.
NESSUNO = r"\\.\pipe\mascotte-nessuno" if WINDOWS else os.path.join(os.environ["MASCOTTE_DIR"], "nessuno.sock")
PERMESSO = {
    "session_id": "s1",
    "cwd": r"C:\progetti\alfa",
    "hook_event_name": "PermissionRequest",
    "tool_name": "Bash",
    "tool_input": {"command": "rm -rf build"},
}
DOMANDA = {
    "session_id": "s7",
    "cwd": r"C:\progetti\delta",
    "hook_event_name": "PermissionRequest",
    "tool_name": "AskUserQuestion",
    "tool_input": {"questions": [
        {"question": "Quale database?", "header": "DB", "multiSelect": False,
         "options": [{"label": "SQLite", "description": "un file"}, {"label": "Postgres", "description": "un server"}]},
        {"question": "Che cosa aggiungo?", "header": "Extra", "multiSelect": True,
         "options": [{"label": "test"}, {"label": "docs"}, {"label": "CI"}]},
    ]},
}
RISPOSTE = {"answers": {"Quale database?": "Postgres", "Che cosa aggiungo?": ["CI", "test"]}}


@pytest.fixture(scope="module")
def server():
    return Server().avvia()


def lancia(dati, exe=sys.executable, env=None, attendi=True):
    p = subprocess.Popen(
        [exe, HOOK, dati.get("hook_event_name", "")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env={**os.environ, **(env or {})},
    )
    p.stdin.write(json.dumps(dati).encode())
    p.stdin.close()
    if not attendi:
        return p
    inizio = time.monotonic()
    out = p.stdout.read().decode()
    p.wait(timeout=30)
    return p.returncode, out.strip(), time.monotonic() - inizio


def aspetta(condizione, entro=10):
    fine = time.monotonic() + entro
    while time.monotonic() < fine:
        if condizione():
            return True
        time.sleep(0.05)
    return False


def clicca_quando_arriva(server, scelta):
    def lavoro():
        assert aspetta(lambda: server.stato_ui()["richiesta"])
        server.decidi(server.stato_ui()["richiesta"]["id"], scelta)
    threading.Thread(target=lavoro, daemon=True).start()


def test_app_chiusa_esce_subito_senza_decisione():
    codice, out, durata = lancia(PERMESSO, env={"MASCOTTE_PIPE": NESSUNO})
    assert (codice, out) == (0, "")
    assert durata < 1.5, durata


@pytest.mark.parametrize("exe", [sys.executable, PYTHONW] if WINDOWS else [sys.executable])
def test_consenti(server, exe):
    clicca_quando_arriva(server, "allow")
    codice, out, _ = lancia(PERMESSO, exe=exe)
    assert codice == 0
    assert json.loads(out)["hookSpecificOutput"]["decision"] == {"behavior": "allow"}


def test_nega(server):
    clicca_quando_arriva(server, "deny")
    codice, out, _ = lancia(PERMESSO)
    assert codice == 0
    assert json.loads(out)["hookSpecificOutput"]["decision"]["behavior"] == "deny"


def test_timeout_app_nessuna_decisione(server):
    server.tempo_decisione = 1
    try:
        codice, out, durata = lancia(PERMESSO)
    finally:
        server.tempo_decisione = 108
    assert (codice, out) == (0, "")
    assert durata < 5
    assert server.stato_ui()["richiesta"] is None
    assert server.stato_ui()["riassunto"]["stato"] == "attesa"  # si risponde nel terminale


@pytest.mark.parametrize("richiesta", [PERMESSO, DOMANDA])
def test_timeout_hook_nessuna_decisione(server, richiesta):
    codice, out, durata = lancia(richiesta, env={"MASCOTTE_TEMPO_DECISIONE": "1"})
    assert (codice, out) == (0, "")
    assert durata < 5
    assert aspetta(lambda: server.stato_ui()["richiesta"] is None)  # la card sparisce


def test_hook_ucciso_la_card_sparisce(server):
    p = lancia(PERMESSO, attendi=False)
    assert aspetta(lambda: server.stato_ui()["richiesta"])
    p.kill()
    p.wait()
    assert aspetta(lambda: server.stato_ui()["richiesta"] is None, entro=3)


def test_eventi_di_stato_cambiano_la_mascotte(server):
    base = {"session_id": "s2", "cwd": r"C:\progetti\beta"}
    codice, out, durata = lancia({**base, "hook_event_name": "PreToolUse", "tool_name": "Grep"})
    assert (codice, out) == (0, "")
    assert durata < 2
    assert aspetta(lambda: server.sessioni.s.get("s2", {}).get("testo") == "Grep")
    lancia({**base, "hook_event_name": "Stop"})
    assert aspetta(lambda: server.sessioni.s["s2"]["stato"] == "finito")
    lancia({**base, "hook_event_name": "SessionEnd"})
    assert aspetta(lambda: "s2" not in server.sessioni.s)


def test_la_finestra_si_cerca_dal_processo_dell_hook(server, monkeypatch):
    import finestre
    cercati = []
    monkeypatch.setattr(finestre, "finestra_di", lambda pid: cercati.append(pid) or 4242)
    monkeypatch.setattr(finestre, "esiste", lambda h: bool(h))  # 4242 è finta: falla passare per vera
    base = {"session_id": "s3", "cwd": r"C:\progetti\gamma"}
    p = lancia({**base, "hook_event_name": "SessionStart"}, attendi=False)
    p.wait(timeout=10)
    assert aspetta(lambda: server.finestra("s3") == 4242)
    assert cercati == [p.pid]  # il pid all'altro capo della pipe è quello dell'hook
    lancia({**base, "hook_event_name": "PreToolUse", "tool_name": "Read"})
    assert cercati == [p.pid]  # già trovata: non si cerca più
    lancia({**base, "hook_event_name": "SessionEnd"})


def test_la_finestra_si_trova_anche_se_l_hook_non_aspetta(server, monkeypatch):
    # Ricerca vera della catena dei genitori: l'hook deve essere ancora vivo quando parte.
    import finestre
    monkeypatch.setattr(finestre, "_finestre_principali", lambda: {os.getpid(): 999})
    codice, out, _ = lancia({"session_id": "s4", "cwd": "C:/x", "hook_event_name": "SessionStart"})
    assert (codice, out) == (0, "")
    assert aspetta(lambda: server.finestra("s4") == 999, entro=3)
    lancia({"session_id": "s4", "hook_event_name": "SessionEnd"})


def test_una_finestra_chiusa_si_cerca_di_nuovo(server, monkeypatch):
    import finestre
    cercati = []
    monkeypatch.setattr(finestre, "finestra_di", lambda pid: cercati.append(pid) or 4243)
    base = {"session_id": "s5", "cwd": "C:/x"}
    lancia({**base, "hook_event_name": "SessionStart"})
    assert aspetta(lambda: server.finestra("s5") == 4243)
    monkeypatch.setattr(finestre, "esiste", lambda h: False)  # il terminale è stato chiuso
    lancia({**base, "hook_event_name": "PreToolUse", "tool_name": "Read"})
    assert aspetta(lambda: len(cercati) == 2)
    lancia({**base, "hook_event_name": "SessionEnd"})


def test_finestra_chiusa_e_non_ritrovata_azzera_handle(server, monkeypatch):
    import finestre
    monkeypatch.setattr(finestre, "finestra_di", lambda pid: 4244)
    monkeypatch.setattr(finestre, "esiste", lambda h: bool(h))
    base = {"session_id": "s6", "cwd": "C:/x"}
    lancia({**base, "hook_event_name": "SessionStart"})
    assert aspetta(lambda: server.finestra("s6") == 4244)
    monkeypatch.setattr(finestre, "esiste", lambda h: False)
    monkeypatch.setattr(finestre, "finestra_di", lambda pid: 0)
    lancia({**base, "hook_event_name": "PreToolUse", "tool_name": "Read"})
    assert aspetta(lambda: server.finestra("s6") == 0)
    lancia({**base, "hook_event_name": "SessionEnd"})


def test_lo_stato_ha_un_numero_crescente(server):
    # app.js scarta gli stati più vecchi dell'ultimo applicato: evaluate_js può riordinarli.
    a, b = server.stato_ui()["seq"], server.stato_ui()["seq"]
    assert b > a


def test_decisione_dopo_la_scadenza_e_rifiutata(server):
    server.tempo_decisione = 0.3
    try:
        p = lancia(PERMESSO, attendi=False)
        assert aspetta(lambda: server.stato_ui()["richiesta"])
        rid = server.stato_ui()["richiesta"]["id"]
        assert aspetta(lambda: server.stato_ui()["richiesta"] is None, entro=3)
        assert server.decidi(rid, "allow") is False
        p.wait(timeout=10)
        assert p.stdout.read() == b""
    finally:
        server.tempo_decisione = 108


def test_risposta_alla_domanda_dalla_bolla(server):
    clicca_quando_arriva(server, json.dumps(RISPOSTE))
    codice, out, _ = lancia(DOMANDA)
    assert codice == 0
    assert json.loads(out)["hookSpecificOutput"]["decision"] == {
        "behavior": "allow",
        "updatedInput": {**DOMANDA["tool_input"], "answers": {"Quale database?": "Postgres", "Che cosa aggiungo?": "test, CI"}},
    }
    assert aspetta(lambda: server.sessioni.s["s7"]["stato"] == "lavoro")


def test_la_card_della_domanda_porta_le_domande_e_accetta_solo_risposte(server):
    p = lancia(DOMANDA, attendi=False)
    try:
        assert aspetta(lambda: server.stato_ui()["richiesta"])
        r = server.stato_ui()["richiesta"]
        assert r["domande"] == DOMANDA["tool_input"]["questions"]
        assert server.sessioni.s["s7"]["testo"] == "ti fa una domanda"
        for non_risposta in ("allow", "deny", "boh", json.dumps({"answers": {"Quale database?": "Postgres"}})):
            assert server.decidi(r["id"], non_risposta) is False
        assert server.decidi(r["id"], json.dumps(RISPOSTE)) is True
        p.wait(timeout=10)
        assert json.loads(p.stdout.read())["hookSpecificOutput"]["decision"]["behavior"] == "allow"
    finally:
        p.kill()


def test_un_permesso_non_accetta_risposte_e_non_porta_domande(server):
    p = lancia(PERMESSO, attendi=False)
    try:
        assert aspetta(lambda: server.stato_ui()["richiesta"])
        r = server.stato_ui()["richiesta"]
        assert r["domande"] is None
        assert server.decidi(r["id"], json.dumps(RISPOSTE)) is False
        assert server.decidi(r["id"], "deny") is True
        p.wait(timeout=10)
        assert json.loads(p.stdout.read())["hookSpecificOutput"]["decision"]["behavior"] == "deny"
    finally:
        p.kill()


@pytest.mark.parametrize("richiesta", [PERMESSO, DOMANDA])
def test_rispondi_nel_terminale_libera_subito_l_hook(server, richiesta):
    clicca_quando_arriva(server, "terminale")
    codice, out, durata = lancia(richiesta)
    assert (codice, out) == (0, "")  # nessuna decisione: Claude Code chiede nel terminale
    assert durata < 5
    assert aspetta(lambda: server.stato_ui()["richiesta"] is None)


def test_risposte_lunghe_arrivano_intere(server):
    lunga = "x" * 1900
    domande = [{"question": f"D{i}?", "multiSelect": True,
                "options": [{"label": f"{j}{lunga}"} for j in range(4)]} for i in range(4)]
    richiesta = {**DOMANDA, "tool_input": {"questions": domande}}
    risposte = {d["question"]: [o["label"] for o in d["options"]] for d in domande}
    clicca_quando_arriva(server, json.dumps({"answers": risposte}))
    codice, out, _ = lancia(richiesta)
    assert codice == 0
    answers = json.loads(out)["hookSpecificOutput"]["decision"]["updatedInput"]["answers"]
    assert answers["D3?"] == ", ".join(risposte["D3?"])


def test_hook_nuovo_con_la_mascotte_vecchia_va_al_terminale(tmp_path):
    # La mascotte già aperta ha il server vecchio: per AskUserQuestion non aspetta e chiude
    # la connessione. L'hook nuovo deve uscire subito, senza decisione.
    import canale
    from multiprocessing.connection import Listener
    if WINDOWS:
        pipe = rf"\\.\pipe\sharclaude-vecchia-{os.getpid()}"
    else:
        pipe = os.path.join(os.environ["MASCOTTE_DIR"], "vecchia.sock")  # tmp_path può superare i 104 caratteri
    ascolta = Listener(pipe, family=canale.FAMIGLIA, authkey=canale.chiave_o_nuova())

    def vecchio_server():
        with ascolta.accept() as conn:
            conn.recv_bytes()
    threading.Thread(target=vecchio_server, daemon=True).start()
    try:
        codice, out, durata = lancia(DOMANDA, env={"MASCOTTE_PIPE": pipe})
    finally:
        ascolta.close()
    assert (codice, out) == (0, "")
    assert durata < 2


def test_chiave_creata_una_volta_sola(tmp_path, monkeypatch):
    import canale
    monkeypatch.setattr(canale, "CARTELLA", tmp_path)
    monkeypatch.setattr(canale, "FILE_CHIAVE", tmp_path / "chiave")
    chiavi = []
    fili = [threading.Thread(target=lambda: chiavi.append(canale.chiave_o_nuova())) for _ in range(8)]
    for f in fili:
        f.start()
    for f in fili:
        f.join()
    assert len(set(chiavi)) == 1 and chiavi[0] == (tmp_path / "chiave").read_bytes()


@pytest.fixture
def chiude_superate(server):
    server.chiudi_superate = True  # su Windows è spento: lo si prova lo stesso
    yield server
    server.chiudi_superate = sys.platform != "win32"


@pytest.mark.parametrize("evento", ["PostToolUse", "PostToolUseFailure"])
def test_consenti_nel_terminale_toglie_la_card(chiude_superate, evento):
    server = chiude_superate
    richiesta = {**PERMESSO, "session_id": "t1"}
    p = lancia(richiesta, attendi=False)
    try:
        assert aspetta(lambda: server.stato_ui()["richiesta"])
        lancia({**richiesta, "hook_event_name": evento, "tool_input": {"command": "altro"}})
        time.sleep(0.5)
        assert server.stato_ui()["richiesta"]  # un altro comando: la card resta
        lancia({**richiesta, "hook_event_name": evento})
        assert aspetta(lambda: server.stato_ui()["richiesta"] is None, entro=3)
        p.wait(timeout=5)
        assert p.stdout.read() == b""  # nessuna decisione
    finally:
        p.kill()
        lancia({"session_id": "t1", "hook_event_name": "SessionEnd"})


def test_nega_nel_terminale_toglie_la_card_alla_fine_del_turno(chiude_superate):
    server = chiude_superate
    richiesta = {**PERMESSO, "session_id": "t2"}
    p = lancia(richiesta, attendi=False)
    try:
        assert aspetta(lambda: server.stato_ui()["richiesta"])
        lancia({"session_id": "t2", "hook_event_name": "Stop", "agent_id": "a1"})  # un agente: non basta
        lancia({"session_id": "altra", "hook_event_name": "Stop"})  # un'altra sessione: nemmeno
        time.sleep(0.5)
        assert server.stato_ui()["richiesta"]
        lancia({"session_id": "t2", "hook_event_name": "Stop"})
        assert aspetta(lambda: server.stato_ui()["richiesta"] is None, entro=3)
        p.wait(timeout=5)
        assert p.stdout.read() == b""
    finally:
        p.kill()
        lancia({"session_id": "t2", "hook_event_name": "SessionEnd"})
        lancia({"session_id": "altra", "hook_event_name": "SessionEnd"})


def test_senza_chiudi_superate_la_card_resta(server):
    server.chiudi_superate = False  # Windows: decide solo l'hook
    richiesta = {**PERMESSO, "session_id": "t3"}
    p = lancia(richiesta, attendi=False)
    try:
        assert aspetta(lambda: server.stato_ui()["richiesta"])
        lancia({"session_id": "t3", "hook_event_name": "Stop"})
        time.sleep(0.5)
        assert server.stato_ui()["richiesta"]
    finally:
        server.chiudi_superate = sys.platform != "win32"
        p.kill()
        assert aspetta(lambda: server.stato_ui()["richiesta"] is None, entro=3)
        lancia({"session_id": "t3", "hook_event_name": "SessionEnd"})
