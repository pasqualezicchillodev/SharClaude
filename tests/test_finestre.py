"""Ricerca della finestra di una sessione su Windows (finestre_win.py, importato come finestre)."""
import ctypes
import os
import sys

import pytest

if sys.platform != "win32":
    pytest.skip("solo Windows (macOS: test_finestre_mac.py)", allow_module_level=True)

from ctypes import wintypes  # noqa: E402

import finestre  # noqa: E402


def test_antenati_partono_dal_processo():
    catena = finestre.antenati(os.getpid())
    assert [p for p, _ in catena[:2]] == [os.getpid(), os.getppid()]
    assert catena[0][1].lower().startswith("python")


def test_risale_fino_alla_prima_finestra_e_non_oltre_explorer(monkeypatch):
    catena = [(1, "pythonw.exe"), (2, "bash.exe"), (3, "claude.exe"), (4, "explorer.exe"), (5, "x.exe")]
    monkeypatch.setattr(finestre, "antenati", lambda pid: catena)
    monkeypatch.setattr(finestre, "_finestre_principali", lambda: {3: 300, 4: 400, 5: 500})
    assert finestre.finestra_di(1) == 300
    monkeypatch.setattr(finestre, "_finestre_principali", lambda: {4: 400, 5: 500})
    assert finestre.finestra_di(1) == 0  # la barra delle applicazioni non è la sessione


def test_porta_avanti_senza_finestra_non_fa_niente():
    assert finestre.porta_avanti(0) is False
    assert finestre.porta_avanti(0x7FFF0000) is False  # handle che non esiste


def test_finestra_del_client_con_una_connessione_sbagliata():
    assert finestre.finestra_del_client(object()) == 0


def test_finestra_ridotta_si_ripristina_senza_bloccare(monkeypatch):
    # ShowWindow aspetterebbe un programma bloccato; ShowWindowAsync no.
    chiamate = []
    monkeypatch.setattr(finestre.u32, "IsWindow", lambda h: 1)
    monkeypatch.setattr(finestre.u32, "IsIconic", lambda h: 1)
    monkeypatch.setattr(finestre.u32, "ShowWindow", lambda h, c: chiamate.append("ShowWindow"))
    monkeypatch.setattr(finestre.u32, "ShowWindowAsync", lambda h, c: chiamate.append("ShowWindowAsync"))
    monkeypatch.setattr(finestre.u32, "SetForegroundWindow", lambda h: 1)
    assert finestre.porta_avanti(123) is True
    assert chiamate == ["ShowWindowAsync"]


def test_finestra_console_trova_rootowner_e_libera_console(monkeypatch):
    attaccati, liberati = [], []
    attaccato = False

    def attach(pid):
        nonlocal attaccato
        attaccati.append(pid)
        if pid == 20:
            attaccato = True
            return 1
        return 0

    def free():
        nonlocal attaccato
        liberati.append(True)
        attaccato = False
        return 1

    monkeypatch.setattr(finestre, "antenati", lambda pid: [(10, "pythonw.exe"), (20, "pwsh.exe")])
    monkeypatch.setattr(finestre, "_finestre_principali", lambda: {})
    monkeypatch.setattr(finestre.k32, "GetConsoleWindow", lambda: 555 if attaccato else 0)
    monkeypatch.setattr(finestre.k32, "AttachConsole", attach)
    monkeypatch.setattr(finestre.k32, "FreeConsole", free)
    monkeypatch.setattr(finestre.u32, "GetAncestor", lambda h, f: 777 if h == 555 and f == finestre.GA_ROOTOWNER else 0)
    monkeypatch.setattr(finestre.u32, "IsWindowVisible", lambda h: 1 if h == 777 else 0)
    monkeypatch.setattr(
        finestre.u32,
        "GetWindowThreadProcessId",
        lambda h, ptr: ctypes.cast(ptr, ctypes.POINTER(wintypes.DWORD)).__setitem__(0, 9999) or 1,
    )
    assert finestre.finestra_di(10) == 777
    assert attaccati == [10, 20]
    assert len(liberati) == 1


def test_finestra_console_non_tocca_console_gia_presente(monkeypatch):
    chiamate = []
    monkeypatch.setattr(finestre.k32, "GetConsoleWindow", lambda: 111)
    monkeypatch.setattr(finestre.k32, "AttachConsole", lambda p: chiamate.append(("attach", p)) or 1)
    monkeypatch.setattr(finestre.k32, "FreeConsole", lambda: chiamate.append(("free",)) or 1)
    assert finestre._finestra_console([(10, "pwsh.exe")]) == 0
    assert chiamate == []


def test_finestra_console_ignora_nascoste_o_proprie_e_libera_sempre(monkeypatch):
    liberati = []
    attaccato = False

    def attach(pid):
        nonlocal attaccato
        attaccato = True
        return 1

    def free():
        nonlocal attaccato
        liberati.append(True)
        attaccato = False
        return 1

    monkeypatch.setattr(finestre.k32, "GetConsoleWindow", lambda: 555 if attaccato else 0)
    monkeypatch.setattr(finestre.k32, "AttachConsole", attach)
    monkeypatch.setattr(finestre.k32, "FreeConsole", free)
    monkeypatch.setattr(finestre.u32, "GetAncestor", lambda h, f: 777)

    # Finestra nascosta
    monkeypatch.setattr(finestre.u32, "IsWindowVisible", lambda h: 0)
    assert finestre._finestra_console([(10, "pwsh.exe")]) == 0
    assert len(liberati) == 1

    # Finestra visibile ma appartenente al processo corrente
    monkeypatch.setattr(finestre.u32, "IsWindowVisible", lambda h: 1)
    monkeypatch.setattr(
        finestre.u32,
        "GetWindowThreadProcessId",
        lambda h, ptr: ctypes.cast(ptr, ctypes.POINTER(wintypes.DWORD)).__setitem__(0, os.getpid()) or 1,
    )
    assert finestre._finestra_console([(10, "pwsh.exe")]) == 0
    assert len(liberati) == 2


def test_mantieni_sopra_usa_hwnd_topmost(monkeypatch):
    chiamate = []
    monkeypatch.setattr(finestre, "esiste", lambda h: h == 100)
    monkeypatch.setattr(
        finestre.u32,
        "SetWindowPos",
        lambda h, after, x, y, w, hh, flags: chiamate.append((h, after, flags)) or 1,
    )
    assert finestre.mantieni_sopra(0) is False
    assert finestre.mantieni_sopra(100) is True
    assert finestre.mantieni_sopra(100, aggiorna_stile=True) is True
    base = finestre.SWP_NOMOVE | finestre.SWP_NOSIZE | finestre.SWP_NOACTIVATE
    assert chiamate == [
        (100, finestre.HWND_TOPMOST, base),
        (100, finestre.HWND_TOPMOST, base | finestre.SWP_FRAMECHANGED),
    ]


def test_coperta_da_normale_rileva_solo_finestre_visibili_non_topmost(monkeypatch):
    monkeypatch.setattr(finestre, "esiste", lambda h: h == 100)

    # Caso 1: WS_EX_TOPMOST perso
    monkeypatch.setattr(finestre.u32, "GetWindowLongPtrW", lambda h, idx: 0)
    assert finestre.coperta_da_normale(100) is True

    # Caso 2: sopra c'è una finestra visibile non topmost -> coperta
    monkeypatch.setattr(
        finestre.u32,
        "GetWindowLongPtrW",
        lambda h, idx: finestre.WS_EX_TOPMOST if h in (100, 200) else 0,
    )
    monkeypatch.setattr(finestre.u32, "GetWindow", lambda h, cmd: {100: 200, 200: 300, 300: 0}[h])
    monkeypatch.setattr(finestre.u32, "IsWindowVisible", lambda h: 1 if h in (200, 300) else 0)
    assert finestre.coperta_da_normale(100) is True

    # Caso 3: sopra ci sono solo finestre topmost o nascoste -> non coperta
    monkeypatch.setattr(finestre.u32, "IsWindowVisible", lambda h: 1 if h == 200 else 0)
    assert finestre.coperta_da_normale(100) is False
