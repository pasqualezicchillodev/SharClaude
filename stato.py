"""Stato delle sessioni di Claude Code, ricavato dagli eventi degli hook. Logica pura, senza I/O."""
import time
from pathlib import PureWindowsPath

from hook import aspetta_decisione

# Quale sessione mostrare quando ce n'è più d'una: prima quella che richiede attenzione.
PRIORITA = {"attesa": 4, "errore": 3, "lavoro": 2, "finito": 1, "pronto": 0}
# shortcut: una sessione sparisce dopo un'ora senza eventi, ma solo quando arriva un
# evento qualsiasi; se serve che sparisca da sola, aggiungere un timer nell'app.
SCADENZA = 3600

PENSA = "sta pensando…"

# Campi di tool_input che dicono che cosa si sta autorizzando (da Coucou, island/hooks.ts).
CAMPI_OBIETTIVO = ("command", "file_path", "path", "url", "query", "pattern", "prompt")


def progetto(cwd: str | None) -> str:
    return PureWindowsPath(cwd).name if cwd else ""


def obiettivo(strumento: str, tool_input) -> str:
    """'Bash · rm -rf build', o solo il nome dello strumento."""
    if isinstance(tool_input, dict):
        for campo in CAMPI_OBIETTIVO:
            valore = tool_input.get(campo)
            if isinstance(valore, str) and valore.strip():
                return f"{strumento} · {valore.strip()}"
    return strumento or "?"


def _transizione(ev: dict) -> tuple[str, str] | None:
    strumento = ev.get("tool_name") or ""
    evento = ev.get("hook_event_name")
    # Gli agenti (anche quelli interni che Claude Code fa girare dopo la risposta) non cambiano
    # lo stato: il loro SubagentStop arrivava dopo lo Stop e rimetteva la mascotte al lavoro.
    # Restano le richieste, che fermano Claude finché non rispondi.
    if (ev.get("agent_id") or evento in ("SubagentStart", "SubagentStop")) and evento != "PermissionRequest":
        return None
    # Il promemoria dopo un minuto di inattività non chiede niente: la mascotte resta com'è.
    if evento == "Notification" and (ev.get("notification_type") == "idle_prompt"
                                     or "waiting for your input" in (ev.get("message") or "")):
        return None
    match evento:
        case "SessionStart":
            return "pronto", "pronto"
        case "UserPromptSubmit" | "PostToolUse":
            return "lavoro", PENSA
        case "PreToolUse":
            return "lavoro", strumento or PENSA
        case "PostToolUseFailure":
            return "errore", f"{strumento} non riuscito"
        case "PermissionRequest" if not aspetta_decisione(ev):
            return "attesa", "rispondi nel terminale"
        case "PermissionRequest" if strumento == "AskUserQuestion":
            return "attesa", "ti fa una domanda"
        case "PermissionRequest":
            return "attesa", f"permesso: {strumento}"
        case "Notification":
            return "attesa", ev.get("message") or "ti aspetta"
        case "Stop":
            return "finito", "finito"
        case "StopFailure":
            return "errore", ev.get("error") or "errore"
    return None


AGENTE_SCADUTO = 600  # s senza eventi: un agente interrotto senza SubagentStop non conta più


def _vista(v: dict, ora: float) -> tuple[str, str]:
    """Stato e testo da mostrare: gli agenti attivi contano come lavoro se la sessione è
    ferma (pronta o finita); attesa ed errore restano in primo piano."""
    attivi = [t for t in v.get("agenti", {}).values() if t >= ora - AGENTE_SCADUTO]
    if attivi and PRIORITA[v["stato"]] < PRIORITA["lavoro"]:
        return "lavoro", "un agente al lavoro" if len(attivi) == 1 else f"{len(attivi)} agenti al lavoro"
    return v["stato"], v["testo"]


class Sessioni:
    def __init__(self):
        self.s: dict[str, dict] = {}

    def applica(self, ev: dict, ora: float | None = None, finestra: int | None = None) -> None:
        """`finestra`: handle della finestra che ospita la sessione (finestre.py), 0 se ignota."""
        ora = time.time() if ora is None else ora
        sid = ev.get("session_id") or "?"
        if ev.get("hook_event_name") == "SessionEnd":
            self.s.pop(sid, None)
            return
        aid = ev.get("agent_id")
        if aid and ev.get("agent_type"):
            # Agente lanciato dall'utente (quelli interni di Claude Code non hanno agent_type):
            # la sessione si mostra al lavoro finché ne resta qualcuno attivo.
            sessione = self._sessione(sid, ev, ora)
            if ev.get("hook_event_name") == "SubagentStop":
                sessione["agenti"].pop(aid, None)
            else:
                sessione["agenti"][aid] = ora
            sessione["agg"] = ora
        nuovo = _transizione(ev)
        if nuovo is None:
            return
        sessione = self._sessione(sid, ev, ora)
        sessione["stato"], sessione["testo"] = nuovo
        sessione["agg"] = ora
        if finestra is not None:
            sessione["finestra"] = finestra

    def _sessione(self, sid: str, ev: dict, ora: float) -> dict:
        return self.s.setdefault(sid, {"progetto": progetto(ev.get("cwd")), "stato": "pronto",
                                       "testo": "pronto", "agg": ora, "agenti": {}})

    def finestra(self, sid: str) -> int:
        return self.s.get(sid, {}).get("finestra", 0)

    def risolto(self, sid: str, ora: float | None = None) -> None:
        """Permesso deciso o ritirato: Claude riprende a lavorare."""
        if sid in self.s:
            self.s[sid].update(stato="lavoro", testo=PENSA, agg=time.time() if ora is None else ora)

    def riassunto(self, ora: float | None = None) -> dict:
        ora = time.time() if ora is None else ora
        for sid in [k for k, v in self.s.items() if v["agg"] < ora - SCADENZA]:
            del self.s[sid]
        if not self.s:
            return {"stato": "pronto", "progetto": "", "testo": "", "altre": 0, "sessione": ""}
        viste = {k: _vista(v, ora) for k, v in self.s.items()}
        sid = max(self.s, key=lambda k: (PRIORITA[viste[k][0]], self.s[k]["agg"]))
        stato, testo = viste[sid]
        return {
            "sessione": sid,  # il clic sulla pill porta avanti la sua finestra
            "stato": stato,
            "progetto": self.s[sid]["progetto"],
            "testo": testo,
            "altre": len(self.s) - 1,
        }
