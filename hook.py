"""Relay che Claude Code lancia a ogni evento di hook.

Legge il JSON dell'hook da stdin, lo passa all'app della mascotte sul canale locale
(canale.py: named pipe su Windows, socket Unix su macOS) e, solo per PermissionRequest, aspetta il clic su Consenti o Nega o le
risposte alle domande di AskUserQuestion.

Regola ferrea: non bloccare mai l'agente.
* Se l'app è chiusa (la pipe non esiste) esce subito con exit 0 e senza output:
  Claude Code va avanti come se la mascotte non ci fosse.
* Ogni passo ha una scadenza controllata dal thread principale: se l'app accetta la
  connessione e poi non risponde, l'hook abbandona il lavoro ed esce.
* Senza un clic non stampa nessuna decisione, e Claude Code chiede nel terminale.

Logica adattata da coucou-hook (windows/hook/src/main.rs e reply.rs) del progetto
Coucou, https://github.com/Louis-CFM/coucou
Copyright (c) 2026 Louis Raillé, licenza MIT (testo completo in LICENSE-COUCOU.txt).
"""
import json
import os
import sys
import threading
import time

import canale

# Coucou: l'app rinuncia per prima (108 s), l'hook a 110 s, Claude Code lo uccide a 120 s.
try:  # la variabile serve solo ai test; mai oltre 110 s (Claude Code uccide l'hook a 120)
    TEMPO_DECISIONE = min(float(os.environ.get("MASCOTTE_TEMPO_DECISIONE", 110)), 110)
except ValueError:
    TEMPO_DECISIONE = 110
# Un evento che nessuno aspetta: connessione e scrittura, nient'altro.
TEMPO_EVENTO = 2.0
# Campi che non servono alla mascotte e possono essere enormi.
CAMPI_SCARTATI = ("tool_response", "tool_output", "transcript_path")
MAX_CAMPO = 2000
# Con "allow" vuole anche updatedInput, ma la documentazione non dice che cosa metterci né
# come scegliere il modo dopo il piano, e Coucou non lo gestisce: si approva nel terminale.
# AskUserQuestion invece si risponde dalla bolla, se le domande si possono mostrare (domande()).
SOLO_TERMINALE = {"ExitPlanMode"}
MAX_RISPOSTA = 1024 * 1024  # le risposte alle domande possono superare 1 KB


def prepara(raw: bytes, evento_arg: str = "") -> dict | None:
    """Il payload da inoltrare, o None se stdin non è un oggetto JSON."""
    raw = raw.removeprefix(b"\xef\xbb\xbf")  # alcune shell aggiungono il BOM
    try:
        dati = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return None
    if not isinstance(dati, dict):
        return None
    dati["hook_event_name"] = dati.get("hook_event_name") or evento_arg
    for campo in CAMPI_SCARTATI:
        dati.pop(campo, None)
    if not dati.get("cwd"):
        dati["cwd"] = os.getcwd()
    originale = dati.get("tool_input")
    dati = _tronca(dati)
    if dati.get("tool_input") != originale:
        # La card mostrerebbe un comando incompleto: si approva solo nel terminale.
        dati["mascotte_tagliato"] = True
    return dati


def _tronca(v):
    if isinstance(v, str):
        return v if len(v) <= MAX_CAMPO else v[:MAX_CAMPO] + "…"
    if isinstance(v, list):
        return [_tronca(x) for x in v]
    if isinstance(v, dict):
        return {k: _tronca(x) for k, x in v.items()}
    return v


def domande(dati: dict) -> list | None:
    """Le domande di AskUserQuestion se la bolla le può mostrare tutte come scelte, se no None
    (si risponde nel terminale). Come Coucou (island/hooks.ts, askedQuestions): almeno due
    opzioni con etichetta. In più testi ed etichette distinti, perché le risposte sono
    indicizzate per testo della domanda ed etichetta."""
    tool_input = dati.get("tool_input")
    elenco = tool_input.get("questions") if isinstance(tool_input, dict) else None
    if dati.get("tool_name") != "AskUserQuestion" or not isinstance(elenco, list) or not elenco:
        return None
    testi = set()
    for d in elenco:
        if not isinstance(d, dict) or not isinstance(d.get("question"), str) or not d["question"].strip():
            return None
        opzioni = d.get("options")
        if not isinstance(opzioni, list) or not isinstance(d.get("multiSelect", False), bool):
            return None
        etichette = [o.get("label") if isinstance(o, dict) else None for o in opzioni]
        if not all(isinstance(e, str) and e for e in etichette) or len(set(etichette)) != len(etichette):
            return None
        if len(etichette) < 2 or d["question"] in testi:
            return None
        testi.add(d["question"])
    return elenco


def aspetta_decisione(dati: dict) -> bool:
    if dati.get("hook_event_name") != "PermissionRequest" or dati.get("mascotte_tagliato"):
        return False
    if dati.get("tool_name") == "AskUserQuestion":
        return domande(dati) is not None
    return dati.get("tool_name") not in SOLO_TERMINALE


def _risposte(dati: dict, scelta: str) -> dict | None:
    """Da {"answers": {testo: etichetta | [etichette]}} della bolla al formato documentato
    (https://code.claude.com/docs/en/hooks, AskUserQuestion): testo della domanda → etichetta,
    scelte multiple unite da virgole. None se non risponde esattamente alle domande poste."""
    try:
        risposte = json.loads(scelta)["answers"]
    except (ValueError, TypeError, KeyError):
        return None
    elenco = domande(dati)
    if elenco is None or not isinstance(risposte, dict) or len(risposte) != len(elenco):
        return None
    fuori = {}
    for d in elenco:
        etichette = [o["label"] for o in d["options"]]
        r = risposte.get(d["question"])
        if d.get("multiSelect"):
            if not isinstance(r, list) or not r or not all(isinstance(x, str) and x in etichette for x in r):
                return None
            fuori[d["question"]] = ", ".join(e for e in etichette if e in r)
        elif isinstance(r, str) and r in etichette:
            fuori[d["question"]] = r
        else:
            return None
    return fuori


def risposta(dati: dict, decisione: str | None) -> str | None:
    """La riga da stampare per Claude Code. Formato documentato:
    https://code.claude.com/docs/en/hooks (PermissionRequest decision control).
    Tutto ciò che non è un clic riconosciuto non stampa nulla: il silenzio è sicuro."""
    if not aspetta_decisione(dati):
        return None
    scelta = (decisione or "").strip()
    if dati.get("tool_name") == "AskUserQuestion":
        # "allow" da solo non basta: le risposte vanno in updatedInput, accanto alle domande
        # originali (tool_input non è stato tagliato, se no aspetta_decisione sarebbe False).
        risposte = _risposte(dati, scelta)
        if risposte is None:
            return None
        decision = {"behavior": "allow", "updatedInput": {**dati["tool_input"], "answers": risposte}}
    elif scelta == "allow":
        decision = {"behavior": "allow"}
    elif scelta == "deny":
        decision = {"behavior": "deny", "message": "Negato dalla mascotte"}
    else:
        return None
    return json.dumps(
        {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": decision}},
        separators=(",", ":"),
    )


def parla(dati: dict, attende: bool) -> str | None:
    """Connette, invia e, se serve, aspetta la decisione. None se l'app non c'è."""
    from multiprocessing.connection import Client

    try:
        conn = Client(canale.PIPE, family=canale.FAMIGLIA, authkey=canale.leggi_chiave())
    except Exception:  # pipe assente, chiave assente o sbagliata: l'app non c'è
        return None
    with conn:
        conn.send_bytes(json.dumps(dati, ensure_ascii=False).encode("utf-8"))
        if not attende:
            # L'app chiude appena ha gestito l'evento: intanto, finché questo processo e i suoi
            # genitori sono vivi, risale da loro alla finestra della sessione. Mai oltre 0,5 s.
            try:
                conn.poll(0.5)
            except (EOFError, OSError):
                pass
            return None
        try:
            return conn.recv_bytes(MAX_RISPOSTA).decode("utf-8", "replace")
        except (EOFError, OSError):
            return None


class Genitore:
    """Il processo che ci ha lanciato. Se Claude Code chiude la richiesta perché hai
    risposto nel terminale, può uccidere la shell intermedia e lasciarci orfani:
    in quel caso usciamo subito, e l'app vede chiudersi la pipe e toglie la card."""

    def __init__(self):
        import ctypes

        self._k = ctypes.windll.kernel32
        self._k.OpenProcess.restype = ctypes.c_void_p
        self._k.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        self._h = self._k.OpenProcess(0x00100000, False, os.getppid())  # SYNCHRONIZE

    def andato(self) -> bool:
        return bool(self._h) and self._k.WaitForSingleObject(self._h, 0) == 0


class GenitorePosix:
    """Come Genitore, su macOS: un processo rimasto orfano viene adottato da launchd
    (pid 1), quindi il suo genitore cambia."""

    def __init__(self):
        self._pid = os.getppid()

    def andato(self) -> bool:
        # == 1: il genitore era già morto prima che lo guardassimo.
        return os.getppid() != self._pid or self._pid == 1


def _diario(dati: dict | None) -> None:
    """Diagnosi: se esiste il file-segnale CARTELLA/diario-eventi, ci aggiunge una riga per
    evento (solo nomi e identificativi, niente contenuti). Ogni errore si ignora."""
    try:
        f = canale.CARTELLA / "diario-eventi"
        if dati is not None and f.exists():
            campi = ("hook_event_name", "session_id", "agent_id", "agent_type", "tool_name")
            riga = {"ora": time.strftime("%H:%M:%S")} | {k: dati.get(k) for k in campi if dati.get(k)}
            with open(f, "a", encoding="utf-8") as out:
                out.write(json.dumps(riga) + "\n")
    except Exception:
        pass


def main() -> None:
    dati = prepara(sys.stdin.buffer.read(), sys.argv[1] if len(sys.argv) > 1 else "")
    _diario(dati)
    decisione = None
    if dati is not None:
        attende = aspetta_decisione(dati)
        esito: list = []
        lavoro = threading.Thread(target=lambda: esito.append(parla(dati, attende)), daemon=True)
        lavoro.start()
        scadenza = time.monotonic() + (TEMPO_DECISIONE if attende else TEMPO_EVENTO)
        genitore = (Genitore() if sys.platform == "win32" else GenitorePosix()) if attende else None
        while lavoro.is_alive() and time.monotonic() < scadenza:
            lavoro.join(0.1)
            if genitore and genitore.andato():
                break
        decisione = esito[0] if esito else None
    riga = risposta(dati or {}, decisione)
    if riga and sys.stdout:
        sys.stdout.write(riga + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    try:
        main()
    finally:
        # Esce subito anche se il thread di lavoro è bloccato in una chiamata di sistema.
        os._exit(0)
