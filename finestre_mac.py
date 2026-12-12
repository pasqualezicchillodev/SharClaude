"""macOS: app che ospita una sessione di Claude Code (Terminale, iTerm2, VS Code, Ghostty,
WezTerm, Warp...). Si importa come `finestre` (vedi finestre.py).

Su macOS la "finestra" di una sessione è il pid dell'app che la ospita: il server la cerca
appena arriva un evento, risalendo dal processo dell'hook (il pid lo dà il socket,
LOCAL_PEERPID) ai genitori fino alla prima app con icona nel Dock. Il clic sulla pill
attiva quell'app: si porta avanti l'app, non la singola finestra o scheda.
"""
import ctypes
import os
import socket
import struct
import subprocess
import threading
import time

try:
    import AppKit
    import Quartz
except ImportError:  # senza pyobjc il canale funziona lo stesso, solo senza la pill che attiva
    AppKit = Quartz = None

_libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
PROC_PIDT_SHORTBSDINFO = 13  # anche per i processi di root (login), a differenza di PROC_PIDTBSDINFO
SOL_LOCAL, LOCAL_PEERPID = 0, 0x002
# Processi "server" di un terminale che, staccati dall'app, finiscono sotto launchd:
# dal nome si risale comunque all'app.
SERVER_DI_TERMINALI = {"iTermServer": "com.googlecode.iterm2"}
ATTESA_ATTIVAZIONE = 0.4  # dopo, se l'app non è davanti, si riprova con `open`


class _InfoBSD(ctypes.Structure):  # struct proc_bsdshortinfo (sys/proc_info.h)
    _fields_ = [
        ("pbsi_pid", ctypes.c_uint32), ("pbsi_ppid", ctypes.c_uint32), ("pbsi_pgid", ctypes.c_uint32),
        ("pbsi_status", ctypes.c_uint32), ("pbsi_comm", ctypes.c_char * 16), ("pbsi_flags", ctypes.c_uint32),
        ("pbsi_uid", ctypes.c_uint32), ("pbsi_gid", ctypes.c_uint32), ("pbsi_ruid", ctypes.c_uint32),
        ("pbsi_rgid", ctypes.c_uint32), ("pbsi_svuid", ctypes.c_uint32), ("pbsi_svgid", ctypes.c_uint32),
        ("pbsi_rfu", ctypes.c_uint32),
    ]


_libc.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
_libc.proc_pidinfo.restype = ctypes.c_int


def _info(pid: int) -> tuple[int, str] | None:
    """(pid del genitore, nome del processo), o None se il processo non c'è."""
    i = _InfoBSD()
    if _libc.proc_pidinfo(pid, PROC_PIDT_SHORTBSDINFO, 0, ctypes.byref(i), ctypes.sizeof(i)) != ctypes.sizeof(i):
        return None
    return i.pbsi_ppid, i.pbsi_comm.decode("utf-8", "replace")  # nome troncato a 16 caratteri


def antenati(pid: int) -> list[tuple[int, str]]:
    """(pid, nome) del processo e dei suoi genitori, dal processo in su, launchd escluso."""
    catena: list[tuple[int, str]] = []
    while pid > 1 and len(catena) < 32 and pid not in (p for p, _ in catena):
        info = _info(pid)
        if info is None:
            break
        genitore, nome = info
        catena.append((pid, nome))
        pid = genitore
    return catena


def _finestre_principali() -> dict[int, int]:
    """pid -> pid, per le app normali (con icona nel Dock); mai la mascotte stessa."""
    if AppKit is None:
        return {}
    regolare = AppKit.NSApplicationActivationPolicyRegular
    return {
        int(a.processIdentifier()): int(a.processIdentifier())
        for a in AppKit.NSWorkspace.sharedWorkspace().runningApplications()
        if a.activationPolicy() == regolare and a.processIdentifier() != os.getpid()
    }


def _app_del_server(catena: list[tuple[int, str]]) -> int:
    """Fallback per i terminali che fanno girare le shell in un processo server staccato
    dall'app (iTerm2): l'app si riconosce dal nome del server. 0 se non c'è."""
    if AppKit is None:
        return 0
    for _, nome in catena:
        for prefisso, bundle in SERVER_DI_TERMINALI.items():
            if nome.startswith(prefisso):
                app = AppKit.NSRunningApplication.runningApplicationsWithBundleIdentifier_(bundle)
                if app:
                    return int(app[0].processIdentifier())
    return 0


def finestra_di(pid: int) -> int:
    """Pid della prima app fra gli antenati del processo; 0 se non c'è.
    shortcut: con tmux o screen la catena finisce nel loro server e l'app non si trova."""
    catena = antenati(pid)
    if not catena:
        return 0
    app = _finestre_principali()
    for p, _ in catena:
        if p in app:
            return app[p]
    return _app_del_server(catena)


def _pid_del_client(conn) -> int:
    """Pid del processo all'altro capo del socket Unix (lo dice il kernel)."""
    s = socket.socket(fileno=os.dup(conn.fileno()))
    try:
        return struct.unpack("i", s.getsockopt(SOL_LOCAL, LOCAL_PEERPID, 4))[0]
    finally:
        s.close()


def finestra_del_client(conn) -> int:
    """App della sessione dell'hook all'altro capo del socket; 0 se non si trova."""
    try:
        return finestra_di(_pid_del_client(conn))
    except Exception:  # mai far fallire la gestione dell'evento per questo
        return 0


def _app(pid: int):
    if not pid or AppKit is None:
        return None
    app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    return None if app is None or app.isTerminated() else app


def esiste(pid: int) -> bool:
    """L'app c'è ancora? (un terminale chiuso senza SessionEnd lascia un pid morto)"""
    return _app(pid) is not None


def _davanti(pid: int) -> bool:
    davanti = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    return davanti is not None and davanti.processIdentifier() == pid


def _ha_finestre(pid: int) -> bool:
    """L'app ha almeno una finestra normale (anche ridotta nel Dock o su un'altra scrivania)?
    Il proprietario di una finestra si legge senza permessi di registrazione schermo."""
    if not pid or Quartz is None:
        return False
    elenco = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, Quartz.kCGNullWindowID) or []
    return any(f.get("kCGWindowOwnerPID") == pid and f.get("kCGWindowLayer") == 0 for f in elenco)


def _riprova_con_open(pid: int, percorso: str) -> None:
    """Se macOS ha ignorato la richiesta di attivazione (l'attivazione cooperativa di
    macOS 14+ può negarla a un'app che non è davanti), `open` passa da Launch Services.
    Non se l'app non ha finestre: `open` la "riaprirebbe", e il Terminale aprirebbe una
    finestra nuova con un'altra shell."""
    time.sleep(ATTESA_ATTIVAZIONE)
    if not _davanti(pid) and esiste(pid) and _ha_finestre(pid):
        subprocess.run(["open", "-a", percorso], capture_output=True, timeout=5)


def porta_avanti(pid: int) -> bool:
    """Porta l'app in primo piano, con la sua ultima finestra attiva. Non blocca: la
    verifica e l'eventuale secondo tentativo girano in un thread."""
    app = _app(pid)
    if app is None:
        return False
    if app.isHidden():
        app.unhide()
    ok = bool(app.activateWithOptions_(0))
    url = app.bundleURL()
    if url is not None:
        threading.Thread(target=_riprova_con_open, args=(pid, str(url.path())), daemon=True).start()
    return ok
