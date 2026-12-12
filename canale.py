"""Canale locale fra l'hook e l'app, con chiave condivisa: una named pipe su Windows, un
socket Unix su macOS.

La chiave (32 byte casuali) sta in %LOCALAPPDATA%\\SharClaude\\chiave (su macOS in
~/Library/Application Support/SharClaude/chiave) e la crea l'app al primo avvio.
multiprocessing.connection la usa per un'autenticazione reciproca: l'hook non parla con
un'altra app che si spaccia per la mascotte, e l'app non accetta messaggi da chi non ha
la chiave.

MASCOTTE_DIR e MASCOTTE_PIPE servono solo ai test, per non toccare l'app vera.
"""
import os
import secrets
import sys
import time
from pathlib import Path

WINDOWS = sys.platform == "win32"
if WINDOWS:
    _DATI = Path(os.environ.get("LOCALAPPDATA") or Path.home())
else:  # macOS
    _DATI = Path.home() / "Library" / "Application Support"
CARTELLA = Path(os.environ.get("MASCOTTE_DIR") or _DATI / "SharClaude")
if not os.environ.get("MASCOTTE_DIR") and not CARTELLA.exists() and (_DATI / "mascotte-claude").exists():
    # La cartella dati prima si chiamava mascotte-claude: la si sposta una volta sola.
    # shortcut: se il rename fallisce (file aperto) si riparte da una cartella vuota; basta riavviare.
    try:
        (_DATI / "mascotte-claude").rename(CARTELLA)
    except OSError:
        pass
if WINDOWS:
    FAMIGLIA = "AF_PIPE"
    PIPE = os.environ.get("MASCOTTE_PIPE") or r"\\.\pipe\sharclaude-" + os.environ.get("USERNAME", "utente")
else:
    # Il socket sta nella cartella dati, che è solo dell'utente (0700).
    FAMIGLIA = "AF_UNIX"
    PIPE = os.environ.get("MASCOTTE_PIPE") or str(CARTELLA / "canale.sock")
FILE_CHIAVE = CARTELLA / "chiave"


def leggi_chiave() -> bytes:
    """Solleva OSError se l'app non è mai stata avviata."""
    return FILE_CHIAVE.read_bytes()


def _privato(percorso, flag):
    """macOS: i file nuovi sono leggibili solo dall'utente (0600)."""
    return os.open(percorso, flag, 0o600)


def chiave_o_nuova() -> bytes:
    if WINDOWS:
        CARTELLA.mkdir(parents=True, exist_ok=True)
    else:  # solo dell'utente
        CARTELLA.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with open(FILE_CHIAVE, "xb", opener=None if WINDOWS else _privato) as f:  # esclusivo: due avvii insieme non creano due chiavi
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


def ascolta():
    """Il Listener dell'app. Solleva PermissionError se un'altra istanza è già aperta.

    Windows: la named pipe è già esclusiva, un secondo Listener solleva PermissionError.
    macOS: il file del socket resta dopo un crash, quindi l'istanza unica la decide un
    lock (flock) su un file accanto; chi tiene il lock toglie il socket rimasto e lo rifà.
    """
    from multiprocessing.connection import Listener

    chiave = chiave_o_nuova()
    if WINDOWS:
        return Listener(PIPE, family=FAMIGLIA, authkey=chiave)
    import fcntl

    os.chmod(CARTELLA, 0o700)  # creata magari da aspetto.py con i permessi predefiniti
    blocco = os.open(PIPE + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(blocco)
        raise PermissionError("SharClaude è già aperta") from None
    try:
        os.unlink(PIPE)  # di un'istanza che non c'è più: il lock è nostro
    except FileNotFoundError:
        pass
    try:
        listener = Listener(PIPE, family=FAMIGLIA, authkey=chiave)
        os.chmod(PIPE, 0o600)
    except BaseException:
        os.close(blocco)
        raise
    # Il lock dura quanto il Listener: lo rilascia close() o l'uscita del processo.
    chiudi = listener.close

    def close():
        try:
            chiudi()
        finally:
            try:
                os.close(blocco)
            except OSError:
                pass

    listener.close = close
    return listener
