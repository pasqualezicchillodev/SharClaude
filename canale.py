"""Canale locale fra l'hook e l'app: una named pipe di Windows con chiave condivisa.

La chiave (32 byte casuali) sta in %LOCALAPPDATA%\\SharClaude\\chiave e la crea
l'app al primo avvio. multiprocessing.connection la usa per un'autenticazione
reciproca: l'hook non parla con un'altra app che si spaccia per la mascotte, e
l'app non accetta messaggi da chi non ha la chiave.

MASCOTTE_DIR e MASCOTTE_PIPE servono solo ai test, per non toccare l'app vera.
"""
import os
import secrets
import time
from pathlib import Path

_DATI = Path(os.environ.get("LOCALAPPDATA") or Path.home())
CARTELLA = Path(os.environ.get("MASCOTTE_DIR") or _DATI / "SharClaude")
if not os.environ.get("MASCOTTE_DIR") and not CARTELLA.exists() and (_DATI / "mascotte-claude").exists():
    # La cartella dati prima si chiamava mascotte-claude: la si sposta una volta sola.
    # shortcut: se il rename fallisce (file aperto) si riparte da una cartella vuota; basta riavviare.
    try:
        (_DATI / "mascotte-claude").rename(CARTELLA)
    except OSError:
        pass
PIPE = os.environ.get("MASCOTTE_PIPE") or r"\\.\pipe\sharclaude-" + os.environ.get("USERNAME", "utente")
FILE_CHIAVE = CARTELLA / "chiave"


def leggi_chiave() -> bytes:
    """Solleva OSError se l'app non è mai stata avviata."""
    return FILE_CHIAVE.read_bytes()


def chiave_o_nuova() -> bytes:
    CARTELLA.mkdir(parents=True, exist_ok=True)
    try:
        with open(FILE_CHIAVE, "xb") as f:  # esclusivo: due avvii insieme non creano due chiavi
            f.write(secrets.token_bytes(32))
    except FileExistsError:
        pass
    # Anche se il file esiste già, chi l'ha creato potrebbe non aver ancora scritto i 32 byte:
    # una chiave letta a metà non va mai restituita.
    for _ in range(100):
        chiave = leggi_chiave()
        if len(chiave) == 32:
            return chiave
        time.sleep(0.01)
    return chiave
