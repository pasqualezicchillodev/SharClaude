"""Ricerca dell'app di una sessione su macOS (finestre_mac.py, importato come finestre)."""
import os
import sys
import threading
from multiprocessing.connection import Client, Listener

import pytest

if sys.platform != "darwin":
    pytest.skip("solo macOS (Windows: test_finestre.py)", allow_module_level=True)

import finestre  # noqa: E402


def test_finestre_e_il_modulo_mac():
    assert finestre.__name__ == "finestre_mac"


def test_antenati_partono_dal_processo_e_arrivano_oltre_root():
    catena = finestre.antenati(os.getpid())
    assert [p for p, _ in catena[:2]] == [os.getpid(), os.getppid()]
    assert catena[0][1].lower().startswith("python")
    assert 1 not in [p for p, _ in catena]  # launchd escluso


def test_antenati_di_un_processo_che_non_c_e():
    assert finestre.antenati(0) == []
    assert finestre.antenati(99999999) == []


def test_risale_fino_alla_prima_app(monkeypatch):
    catena = [(1000, "Python"), (999, "zsh"), (998, "claude"), (997, "Code Helper"), (996, "Electron")]
    monkeypatch.setattr(finestre, "antenati", lambda pid: catena)
    monkeypatch.setattr(finestre, "_finestre_principali", lambda: {996: 996, 5: 5})
    assert finestre.finestra_di(1000) == 996
    monkeypatch.setattr(finestre, "_finestre_principali", lambda: {5: 5})
    monkeypatch.setattr(finestre, "_app_del_server", lambda c: 0)
    assert finestre.finestra_di(1000) == 0


class _AppFinta:
    def __init__(self, pid):
        self.pid = pid

    def processIdentifier(self):
        return self.pid


def test_iterm_staccato_si_riconosce_dal_server(monkeypatch):
    # iTerm2 fa girare le shell in iTermServer, figlio di launchd: la catena non arriva all'app.
    class AppKitFinto:
        class NSRunningApplication:
            @staticmethod
            def runningApplicationsWithBundleIdentifier_(bundle):
                return [_AppFinta(4321)] if bundle == "com.googlecode.iterm2" else []

    monkeypatch.setattr(finestre, "antenati", lambda pid: [(10, "Python"), (9, "zsh"), (8, "iTermServer-3.5.")])
    monkeypatch.setattr(finestre, "_finestre_principali", lambda: {})
    monkeypatch.setattr(finestre, "AppKit", AppKitFinto)
    assert finestre.finestra_di(10) == 4321
    monkeypatch.setattr(finestre, "antenati", lambda pid: [(10, "Python"), (9, "tmux")])
    assert finestre.finestra_di(10) == 0


def test_il_pid_del_client_lo_dice_il_socket():
    # Come l'hook, il client resta connesso finché il server non ha letto il pid: dopo che
    # ha chiuso, LOCAL_PEERPID non risponde più (ENOTCONN).
    indirizzo = os.path.join(os.environ["MASCOTTE_DIR"], "pid.sock")
    fatto = threading.Event()

    def client():
        with Client(indirizzo, family="AF_UNIX") as c:
            c.send_bytes(b"x")
            fatto.wait(5)

    with Listener(indirizzo, family="AF_UNIX") as ascolta:
        threading.Thread(target=client, daemon=True).start()
        with ascolta.accept() as conn:
            conn.recv_bytes()
            try:
                assert finestre._pid_del_client(conn) == os.getpid()
            finally:
                fatto.set()


def test_finestra_del_client_con_una_connessione_sbagliata():
    assert finestre.finestra_del_client(object()) == 0


def test_esiste_e_porta_avanti_senza_app():
    assert finestre.esiste(0) is False
    assert finestre.esiste(99999999) is False
    assert finestre.porta_avanti(0) is False
    assert finestre.porta_avanti(99999999) is False


def test_la_mascotte_non_e_mai_la_sessione(monkeypatch):
    assert os.getpid() not in finestre._finestre_principali()


def test_porta_avanti_mostra_e_attiva_l_app(monkeypatch):
    chiamate = []

    class App:
        def isHidden(self):
            return True

        def unhide(self):
            chiamate.append("unhide")

        def activateWithOptions_(self, opzioni):
            chiamate.append(("activate", opzioni))
            return True

        def bundleURL(self):
            return None

    monkeypatch.setattr(finestre, "_app", lambda pid: App())
    assert finestre.porta_avanti(123) is True
    assert chiamate == ["unhide", ("activate", 0)]


def test_se_l_attivazione_e_ignorata_riprova_con_open(monkeypatch):
    lanciati = []
    monkeypatch.setattr(finestre, "ATTESA_ATTIVAZIONE", 0)
    monkeypatch.setattr(finestre, "esiste", lambda pid: True)
    monkeypatch.setattr(finestre.subprocess, "run", lambda cmd, **kw: lanciati.append(cmd))
    monkeypatch.setattr(finestre, "_ha_finestre", lambda pid: True)
    monkeypatch.setattr(finestre, "_davanti", lambda pid: True)
    finestre._riprova_con_open(123, "/Applications/Terminale.app")
    assert lanciati == []  # già davanti: niente secondo tentativo
    monkeypatch.setattr(finestre, "_davanti", lambda pid: False)
    finestre._riprova_con_open(123, "/Applications/Terminale.app")
    assert lanciati == [["open", "-a", "/Applications/Terminale.app"]]


def test_niente_open_se_l_app_non_ha_finestre(monkeypatch):
    # `open -a` su un Terminale senza finestre ne aprirebbe una nuova con una shell nuova.
    lanciati = []
    monkeypatch.setattr(finestre, "ATTESA_ATTIVAZIONE", 0)
    monkeypatch.setattr(finestre, "esiste", lambda pid: True)
    monkeypatch.setattr(finestre, "_davanti", lambda pid: False)
    monkeypatch.setattr(finestre, "_ha_finestre", lambda pid: False)
    monkeypatch.setattr(finestre.subprocess, "run", lambda cmd, **kw: lanciati.append(cmd))
    finestre._riprova_con_open(123, "/Applications/Terminale.app")
    assert lanciati == []


def test_ha_finestre():
    assert finestre._ha_finestre(os.getpid()) is False  # pytest non ha finestre
    assert finestre._ha_finestre(0) is False
