"""Lato app del canale: riceve gli eventi dall'hook, tiene lo stato e le richieste di permesso.

Non dipende dall'interfaccia: l'app gli passa una funzione da chiamare a ogni cambio,
e i test lo usano da solo, senza finestra.
"""
import itertools
import json
import sys
import threading
import time

import canale
import finestre
from hook import aspetta_decisione, domande, risposta
from stato import Sessioni, obiettivo, progetto

# L'app rinuncia prima dell'hook (110 s), così la card sparisce prima che l'hook esca.
TEMPO_DECISIONE = 108
MAX_MESSAGGIO = 4 * 1024 * 1024
# Scelta della bolla "rispondi nel terminale": nessuna decisione, l'hook esce subito in silenzio.
TERMINALE = "terminale"
# Eventi che dicono che a una richiesta si è già risposto nel terminale (vedi _chiudi_superate).
DOPO_LA_RISPOSTA = ("PostToolUse", "PostToolUseFailure", "Stop", "UserPromptSubmit", "SessionEnd")


class Server:
    def __init__(self, al_cambio=lambda: None, tempo_decisione: float = TEMPO_DECISIONE,
                 chiudi_superate: bool = sys.platform != "win32"):
        self.al_cambio = al_cambio
        self.tempo_decisione = tempo_decisione
        # Su Windows la card sparisce quando Claude Code chiude l'hook (hook.Genitore); su macOS
        # Claude Code lo lascia vivo fino al timeout, quindi la si chiude dagli eventi che seguono.
        self.chiudi_superate = chiudi_superate
        self.sessioni = Sessioni()
        self.richieste: dict[int, dict] = {}
        self._lock = threading.Lock()
        self._id = itertools.count(1)
        self._seq = itertools.count(1)
        # Solleva PermissionError se un'altra istanza tiene già il canale: una sola mascotte.
        self._listener = canale.ascolta()

    def avvia(self) -> "Server":
        threading.Thread(target=self._accetta, daemon=True).start()
        return self

    def _accetta(self) -> None:
        while True:
            try:
                conn = self._listener.accept()
            except Exception:  # chiave sbagliata o client sparito durante l'handshake
                continue
            threading.Thread(target=self._gestisci, args=(conn,), daemon=True).start()

    def _gestisci(self, conn) -> None:
        with conn:
            try:
                ev = json.loads(conn.recv_bytes(MAX_MESSAGGIO))
            except Exception:
                return
            if not isinstance(ev, dict):
                return
            sid = ev.get("session_id") or "?"
            with self._lock:
                nota = self.sessioni.finestra(sid)
            # Si cerca ora: l'hook aspetta che chiudiamo la connessione, quindi lui e i suoi
            # genitori sono ancora vivi; dopo, la catena può non esserci più.
            finestra = None if finestre.esiste(nota) else finestre.finestra_del_client(conn)
            with self._lock:
                self.sessioni.applica(ev, finestra=finestra)
            if self.chiudi_superate:
                self._chiudi_superate(ev)
            if aspetta_decisione(ev):
                self._chiedi(conn, ev)
            self._notifica()

    def _chiedi(self, conn, ev: dict) -> None:
        r = {
            "id": next(self._id),
            "sessione": ev.get("session_id") or "?",
            "progetto": progetto(ev.get("cwd")),
            "strumento": ev.get("tool_name") or "?",
            "obiettivo": obiettivo(ev.get("tool_name") or "", ev.get("tool_input")),
            "domande": domande(ev),  # AskUserQuestion: la card mostra le domande, se no None
            "_ev": ev,
            "_pronta": threading.Event(),
            "_decisione": None,
        }
        with self._lock:
            self.richieste[r["id"]] = r
        self._notifica()
        scadenza = time.monotonic() + self.tempo_decisione
        while not r["_pronta"].wait(0.2):
            try:
                # L'hook non manda altro: se la pipe è leggibile o rotta, l'hook è uscito
                # (risposta data nel terminale, o timeout lato Claude Code).
                if conn.poll(0) or time.monotonic() > scadenza:
                    break
            except (EOFError, OSError):
                break
        with self._lock:
            r["_pronta"].set()  # da qui decidi() risponde False: nessuno aspetta più
            decisione = r["_decisione"]
        if decisione:
            try:
                conn.send_bytes(decisione.encode())
            except OSError:
                pass
        with self._lock:
            self.richieste.pop(r["id"], None)
            # Senza clic Claude Code chiede nel terminale: la sessione resta "in attesa".
            if r["_decisione"]:
                self.sessioni.risolto(r["sessione"])

    def _chiudi_superate(self, ev: dict) -> None:
        """Toglie le card a cui si è già risposto nel terminale: l'esito dello stesso strumento
        con lo stesso input (Consenti nel terminale), oppure la fine del turno o un nuovo prompt
        (Nega). Solo richieste della stessa sessione e dello stesso agente."""
        evento = ev.get("hook_event_name")
        if evento not in DOPO_LA_RISPOSTA:
            return
        with self._lock:
            for r in self.richieste.values():
                e = r["_ev"]
                if r["_pronta"].is_set() or e.get("session_id") != ev.get("session_id"):
                    continue
                if evento != "SessionEnd" and e.get("agent_id") != ev.get("agent_id"):
                    continue
                if evento.startswith("PostToolUse") and (
                    e.get("tool_name") != ev.get("tool_name") or e.get("tool_input") != ev.get("tool_input")
                ):
                    continue
                r["_pronta"].set()  # nessuna decisione: l'hook esce in silenzio

    def decidi(self, rid: int, scelta: str) -> bool:
        """`scelta`: "allow", "deny", le risposte alle domande in JSON, o TERMINALE."""
        with self._lock:
            r = self.richieste.get(rid)
            if r is None or r["_pronta"].is_set():
                return False
            if scelta != TERMINALE:
                # Solo ciò che l'hook trasformerà in una decisione: se no un clic si perderebbe.
                if risposta(r["_ev"], scelta) is None:
                    return False
                r["_decisione"] = scelta
            r["_pronta"].set()
        return True

    def finestra(self, sid: str) -> int:
        with self._lock:
            return self.sessioni.finestra(sid)

    def stato_ui(self) -> dict:
        with self._lock:
            coda = sorted(self.richieste.values(), key=lambda r: r["id"])
            richiesta = {k: v for k, v in coda[0].items() if not k.startswith("_")} if coda else None
            # seq: evaluate_js può consegnare gli stati fuori ordine, app.js scarta i vecchi.
            return {
                "seq": next(self._seq),
                "riassunto": self.sessioni.riassunto(),
                "richiesta": richiesta,
                "in_coda": max(len(coda) - 1, 0),
            }

    def _notifica(self) -> None:
        try:
            self.al_cambio()
        except Exception:
            pass
