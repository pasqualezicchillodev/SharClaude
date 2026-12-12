"""Canale su macOS: socket Unix, istanza unica, socket rimasto dopo un crash, permessi."""
import json
import os
import signal
import stat
import subprocess
import sys
import threading
import time
from multiprocessing.connection import Client
from pathlib import Path

import itertools

import pytest

if sys.platform == "win32":
    pytest.skip("solo macOS", allow_module_level=True)

import canale  # noqa: E402
import hook  # noqa: E402

_numero = itertools.count()


@pytest.fixture
def cartella(monkeypatch):
    # Non tmp_path: il percorso di un socket Unix non può superare 104 caratteri.
    c = Path(os.environ["MASCOTTE_DIR"]) / f"m{next(_numero)}"
    monkeypatch.setattr(canale, "CARTELLA", c)
    monkeypatch.setattr(canale, "FILE_CHIAVE", c / "chiave")
    monkeypatch.setattr(canale, "PIPE", str(c / "canale.sock"))
    return c


def test_una_sola_istanza(cartella):
    primo = canale.ascolta()
    try:
        with pytest.raises(PermissionError):
            canale.ascolta()
    finally:
        primo.close()
    canale.ascolta().close()  # chiuso il primo, si riparte


def test_il_socket_rimasto_da_un_crash_si_rifa(cartella):
    cartella.mkdir()
    Path(canale.PIPE).write_text("")  # resto di un'istanza morta: nessuno ascolta
    ascolta = canale.ascolta()
    try:
        threading.Thread(target=lambda: ascolta.accept().close(), daemon=True).start()  # fa l'handshake
        Client(canale.PIPE, family="AF_UNIX", authkey=canale.leggi_chiave()).close()
    finally:
        ascolta.close()


def test_permessi_solo_dell_utente(cartella):
    ascolta = canale.ascolta()
    try:
        assert stat.S_IMODE(os.stat(cartella).st_mode) == 0o700
        assert stat.S_IMODE(os.stat(canale.FILE_CHIAVE).st_mode) == 0o600
        assert stat.S_IMODE(os.stat(canale.PIPE).st_mode) == 0o600
    finally:
        ascolta.close()


def test_genitore_posix_si_accorge_dell_adozione(monkeypatch):
    g = hook.GenitorePosix()
    assert g.andato() is False
    monkeypatch.setattr(hook.os, "getppid", lambda: 1)  # adottato da launchd
    assert g.andato() is True


def test_genitore_posix_gia_orfano_all_avvio(monkeypatch):
    # Il genitore è morto prima ancora che l'hook guardasse: il pid salvato sarebbe già 1.
    monkeypatch.setattr(hook.os, "getppid", lambda: 1)
    assert hook.GenitorePosix().andato() is True


def test_hook_orfano_esce_e_la_card_sparisce(cartella):
    # Claude Code può uccidere la shell intermedia: l'hook, adottato da launchd, esce subito.
    from server import Server

    server = Server().avvia()
    permesso = {"session_id": "orfano", "cwd": "/tmp/x", "hook_event_name": "PermissionRequest",
                "tool_name": "Bash", "tool_input": {"command": "ls"}}
    hook_py = str(Path(__file__).resolve().parent.parent / "hook.py")
    # "; true": la shell non fa exec, resta come genitore intermedio.
    shell = subprocess.Popen(["/bin/sh", "-c", f'"{sys.executable}" "{hook_py}" PermissionRequest; true'],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             env={**os.environ, "MASCOTTE_DIR": str(cartella), "MASCOTTE_PIPE": canale.PIPE})
    shell.stdin.write(json.dumps(permesso).encode())
    shell.stdin.close()
    try:
        fine = time.monotonic() + 10
        while not server.stato_ui()["richiesta"] and time.monotonic() < fine:
            time.sleep(0.05)
        assert server.stato_ui()["richiesta"]
        os.kill(shell.pid, signal.SIGKILL)
        shell.wait()
        fine = time.monotonic() + 3
        while server.stato_ui()["richiesta"] and time.monotonic() < fine:
            time.sleep(0.05)
        assert server.stato_ui()["richiesta"] is None
    finally:
        # Il listener non si chiude: _accetta girerebbe a vuoto su un socket chiuso. La
        # cartella di prova è solo di questo test.
        pass
