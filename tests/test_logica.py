"""Test della logica pura: preparazione del payload, risposta al permesso, stati delle sessioni."""
import json

from hook import MAX_CAMPO, aspetta_decisione, prepara, risposta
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
    # Vogliono updatedInput: ExitPlanMode resta al terminale, a una domanda "allow" non basta.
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


DOMANDA = {
    "hook_event_name": "PermissionRequest",
    "tool_name": "AskUserQuestion",
    "tool_input": {"questions": [
        {"question": "Quale framework?", "header": "Framework", "multiSelect": False,
         "options": [{"label": "React", "description": "a"}, {"label": "Vue", "description": "b"}]},
        {"question": "Quali test?", "header": "Test", "multiSelect": True,
         "options": [{"label": "unit"}, {"label": "e2e"}, {"label": "lint"}]},
    ]},
}


def test_risposte_alle_domande_nel_formato_documentato():
    scelta = json.dumps({"answers": {"Quale framework?": "Vue", "Quali test?": ["lint", "unit"]}})
    assert json.loads(risposta(DOMANDA, scelta)) == {"hookSpecificOutput": {
        "hookEventName": "PermissionRequest",
        "decision": {"behavior": "allow", "updatedInput": {
            **DOMANDA["tool_input"],
            # Scelte multiple unite da virgole, nell'ordine delle opzioni.
            "answers": {"Quale framework?": "Vue", "Quali test?": "unit, lint"},
        }},
    }}


def test_risposte_che_non_rispondono_alle_domande_non_decidono_nulla():
    def r(a, b):
        return json.dumps({"answers": {"Quale framework?": a, "Quali test?": b}})
    for sbagliata in (
        "allow", "deny", "", None, "terminale", "{", "[]", '{"answers": []}', '{"answers": "Vue"}',
        json.dumps({"answers": {"Quale framework?": "Vue"}}),  # manca una domanda
        json.dumps({"answers": {"Quale framework?": "Vue", "Quali test?": ["unit"], "Altro?": "x"}}),
        r("Angular", ["unit"]),  # etichetta che non esiste
        r(["Vue"], ["unit"]),  # lista a una domanda a scelta singola
        r("Vue", []),  # scelta multipla vuota
        r("Vue", "unit"),  # stringa a una domanda a scelta multipla
        r("Vue", [{"label": "unit"}]),
        r("Vue", ["unit", "Vue"]),  # etichetta di un'altra domanda
    ):
        assert risposta(DOMANDA, sbagliata) is None, sbagliata


def test_domande_che_la_bolla_non_sa_mostrare_restano_al_terminale():
    def con(**campi):
        d = {"question": "D?", "options": [{"label": "a"}, {"label": "b"}], **campi}
        return {**DOMANDA, "tool_input": {"questions": [d]}}
    assert aspetta_decisione(con()) and aspetta_decisione(DOMANDA)
    prima = DOMANDA["tool_input"]["questions"][0]
    for cattiva in (
        con(options=[{"label": "solo"}]),  # una sola opzione
        con(options=[{"label": "a"}, {"label": "a"}]),  # etichette uguali
        con(options=[{"label": "a"}, {"description": "senza etichetta"}]),
        con(options="ab"), con(question=""), con(question=None), con(multiSelect="true"),
        {**DOMANDA, "tool_input": {"questions": []}}, {**DOMANDA, "tool_input": {}}, {**DOMANDA, "tool_input": "x"},
        {**DOMANDA, "tool_input": {"questions": [prima, prima]}},  # risposte indicizzate per testo
        {**DOMANDA, "mascotte_tagliato": True},  # testo tagliato: si risponderebbe a un'altra domanda
    ):
        assert not aspetta_decisione(cattiva), cattiva


def test_la_pill_dice_dove_si_risponde():
    s = Sessioni()
    s.applica({**DOMANDA, "session_id": "a", "cwd": "C:/p/alfa"}, ora=1)
    assert s.riassunto(ora=1)["testo"] == "ti fa una domanda"
    s.applica(ev("PermissionRequest", sid="a", tool_name="ExitPlanMode"), ora=2)
    assert s.riassunto(ora=2)["testo"] == "rispondi nel terminale"


def test_agenti_e_promemoria_non_cambiano_lo_stato():
    # Caso reale: dopo lo Stop arrivava il SubagentStop di un agente interno di Claude Code.
    s = Sessioni()
    s.applica(ev("Stop"), ora=0)
    for i, evento in enumerate([
        ev("SubagentStop", agent_id="a1"),
        ev("SubagentStart", agent_id="a1"),
        ev("PreToolUse", tool_name="Bash", agent_id="a1"),
        ev("Notification", notification_type="idle_prompt", message="Claude is waiting for your input"),
        ev("Notification", message="Claude is waiting for your input"),
    ], start=1):
        s.applica(evento, ora=i)
        assert s.riassunto(ora=i)["stato"] == "finito", evento
    # Una richiesta di permesso da un agente invece si vede sempre.
    s.applica(ev("PermissionRequest", tool_name="Bash", agent_id="a1"), ora=9)
    assert s.riassunto(ora=9)["stato"] == "attesa"


def test_agenti_lanciati_contano_come_lavoro_finche_sono_attivi():
    # Sequenza presa dal diario: due worker in background dopo lo Stop della sessione.
    s = Sessioni()
    s.applica(ev("Stop"), ora=0)
    s.applica(ev("PreToolUse", tool_name="Write", agent_id="w1", agent_type="worker"), ora=1)
    s.applica(ev("PreToolUse", tool_name="Bash", agent_id="w2", agent_type="worker"), ora=2)
    r = s.riassunto(ora=2)
    assert (r["stato"], r["testo"]) == ("lavoro", "2 agenti al lavoro")
    s.applica(ev("SubagentStop", agent_id="interno"), ora=3)  # agente interno: ignorato
    s.applica(ev("SubagentStop", agent_id="w1", agent_type="worker"), ora=4)
    assert s.riassunto(ora=4)["testo"] == "un agente al lavoro"
    s.applica(ev("SubagentStop", agent_id="w2", agent_type="worker"), ora=5)
    assert s.riassunto(ora=5)["stato"] == "finito"
    # Un agente interrotto senza SubagentStop smette di contare dopo AGENTE_SCADUTO.
    s.applica(ev("PreToolUse", tool_name="Bash", agent_id="w3", agent_type="worker"), ora=10)
    assert s.riassunto(ora=10)["stato"] == "lavoro"
    assert s.riassunto(ora=10 + 601)["stato"] == "finito"
    # Una richiesta della sessione resta in primo piano anche con agenti attivi.
    s.applica(ev("PreToolUse", tool_name="Bash", agent_id="w4", agent_type="worker"), ora=700)
    s.applica(ev("PermissionRequest", tool_name="Bash"), ora=701)
    assert s.riassunto(ora=701)["stato"] == "attesa"
