"""Windows: finestra che ospita una sessione di Claude Code (Windows Terminal, console o
VS Code). Si importa come `finestre` (vedi finestre.py).

Il server la cerca appena arriva un evento, mentre l'hook è ancora vivo: dal processo
all'altro capo della pipe risale i genitori fino al primo che ha una finestra visibile.
Il clic sulla pill la porta in primo piano.
"""
import ctypes
import os
import threading
from ctypes import wintypes

# DLL proprie: mascotte.pyw imposta argtypes su ctypes.windll.user32, che è condivisa.
k32 = ctypes.WinDLL("kernel32")
u32 = ctypes.WinDLL("user32")


class _Processo(ctypes.Structure):  # PROCESSENTRY32W
    _fields_ = [
        ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260),
    ]


_ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Processo)]
k32.CloseHandle.argtypes = [wintypes.HANDLE]
k32.GetNamedPipeClientProcessId.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG)]
k32.AttachConsole.argtypes = [wintypes.DWORD]
k32.AttachConsole.restype = wintypes.BOOL
k32.FreeConsole.argtypes = []
k32.FreeConsole.restype = wintypes.BOOL
k32.GetConsoleWindow.argtypes = []
k32.GetConsoleWindow.restype = wintypes.HWND
u32.EnumWindows.argtypes = [_ENUM, wintypes.LPARAM]
u32.GetWindow.restype = wintypes.HWND
u32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
u32.GetAncestor.restype = wintypes.HWND
u32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
u32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
u32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
u32.SetWindowPos.restype = wintypes.BOOL
for _f in (u32.IsWindow, u32.IsWindowVisible, u32.IsIconic, u32.GetWindowTextLengthW, u32.SetForegroundWindow):
    _f.argtypes = [wintypes.HWND]
u32.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
GW_OWNER, GA_ROOTOWNER, GW_HWNDPREV, SW_RESTORE = 4, 3, 3, 9
GWL_EXSTYLE, WS_EX_TOPMOST = -20, 0x0008
HWND_TOPMOST = wintypes.HWND(-1)
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_FRAMECHANGED = 0x0001, 0x0002, 0x0010, 0x0020
_lock_console = threading.Lock()


def antenati(pid: int) -> list[tuple[int, str]]:
    """(pid, eseguibile) del processo e dei suoi genitori, dal processo in su."""
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if snap in (None, wintypes.HANDLE(-1).value):
        return []
    processi = {}
    try:
        e = _Processo(dwSize=ctypes.sizeof(_Processo))
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            processi[e.th32ProcessID] = (e.th32ParentProcessID, e.szExeFile)
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    # shortcut: un genitore già chiuso può avere il pid riusato da un processo estraneo; si
    # sbaglia finestra solo se quello ne ha una visibile. Se capita, confrontare gli orari di
    # avvio (GetProcessTimes).
    catena: list[tuple[int, str]] = []
    while pid in processi and len(catena) < 32 and pid not in (p for p, _ in catena):
        genitore, exe = processi[pid]
        catena.append((pid, exe))
        pid = genitore
    return catena


def _finestre_principali() -> dict[int, int]:
    """pid -> la sua finestra principale visibile più in alto (con titolo e senza proprietaria)."""
    trovate: dict[int, int] = {}

    def una(h, _):
        if u32.IsWindowVisible(h) and not u32.GetWindow(h, GW_OWNER):
            pid = wintypes.DWORD()
            u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
            # Le finestre della mascotte no: il titolo lo chiederebbe al thread dell'interfaccia.
            if pid.value != os.getpid() and u32.GetWindowTextLengthW(h):
                trovate.setdefault(pid.value, h)
        return True

    u32.EnumWindows(_ENUM(una), 0)
    return trovate


def _finestra_console(catena: list[tuple[int, str]]) -> int:
    """Fallback per Windows Terminal aperto come terminale predefinito: si attacca alla
    console di un antenato e risale dal PseudoConsoleWindow alla finestra radice."""
    with _lock_console:
        if k32.GetConsoleWindow():  # non staccare mai la console propria (es. python.exe o pytest)
            return 0
        for p, _ in catena:
            if not k32.AttachConsole(p):
                continue
            try:
                hc = k32.GetConsoleWindow()
                if not hc:
                    continue
                radice = u32.GetAncestor(hc, GA_ROOTOWNER) or hc
                if u32.IsWindowVisible(radice):
                    wpid = wintypes.DWORD()
                    u32.GetWindowThreadProcessId(radice, ctypes.byref(wpid))
                    if wpid.value != os.getpid():
                        return int(radice)
            finally:
                k32.FreeConsole()
    return 0


def finestra_di(pid: int) -> int:
    """Primo antenato del processo con una finestra visibile: Windows Terminal, VS Code o la
    console di conhost (Windows la attribuisce alla shell che l'ha aperta). 0 se non c'è.
    shortcut: con più finestre dello stesso Windows Terminal o VS Code prende quella più in
    alto, e non cambia scheda; per fare meglio serve il pid della shell per ogni scheda."""
    catena: list[tuple[int, str]] = []
    for p, exe in antenati(pid):
        if exe.lower() == "explorer.exe":  # oltre c'è la shell di Windows: barra, cartelle aperte
            break
        catena.append((p, exe))
    if not catena:
        return 0
    finestre = _finestre_principali()
    for p, _ in catena:
        if p in finestre:
            return finestre[p]
    return _finestra_console(catena)


def finestra_del_client(conn) -> int:
    """Finestra della sessione dell'hook all'altro capo della pipe; 0 se non si trova."""
    try:
        pid = wintypes.ULONG()
        # _handle: la pipe dietro multiprocessing.connection.PipeConnection.
        if not k32.GetNamedPipeClientProcessId(conn._handle, ctypes.byref(pid)):
            return 0
        return finestra_di(pid.value)
    except Exception:  # mai far fallire la gestione dell'evento per questo
        return 0


def esiste(hwnd: int) -> bool:
    """La finestra c'è ancora? (un terminale chiuso senza SessionEnd lascia un handle morto)"""
    return bool(hwnd) and bool(u32.IsWindow(hwnd))


def porta_avanti(hwnd: int) -> bool:
    """Porta la finestra in primo piano. Windows lo concede perché il clic sulla pill è
    l'ultimo input ricevuto da questo processo; se lo nega, fa lampeggiare il suo pulsante."""
    if not esiste(hwnd):
        return False
    if u32.IsIconic(hwnd):
        u32.ShowWindowAsync(hwnd, SW_RESTORE)  # asincrona: un programma bloccato non blocca la mascotte
    return bool(u32.SetForegroundWindow(hwnd))


def mantieni_sopra(hwnd: int, aggiorna_stile: bool = False) -> bool:
    """Porta o mantiene `hwnd` nello strato HWND_TOPMOST senza rubare il fuoco."""
    if not esiste(hwnd):
        return False
    flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | (SWP_FRAMECHANGED if aggiorna_stile else 0)
    return bool(u32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags))


def coperta_da_normale(hwnd: int) -> bool:
    """True se `hwnd` ha perso WS_EX_TOPMOST o ha sopra una finestra visibile non topmost
    (menu Start o menu contestuali restano topmost e non vengono scavalcati)."""
    if not esiste(hwnd):
        return False
    if not (u32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST):
        return True
    prev = u32.GetWindow(hwnd, GW_HWNDPREV)
    passi = 0
    while prev and passi < 64:
        if u32.IsWindowVisible(prev) and not (u32.GetWindowLongPtrW(prev, GWL_EXSTYLE) & WS_EX_TOPMOST):
            return True
        prev = u32.GetWindow(prev, GW_HWNDPREV)
        passi += 1
    return False
