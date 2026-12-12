"""Mascotte di Claude Code: avvio dell'app (finestra trasparente PySide6, sempre in primo piano).

Si vedono solo la mascotte e, quando servono, la pill e la card del permesso: i clic nelle
zone vuote passano ai programmi sotto. Trascinala tenendo premuta la mascotte.

Doppio clic su questo file, oppure: pythonw mascotte.pyw (su macOS: python mascotte.pyw)
"""
import ctypes
import json
import math
import os
import sys
import zipfile
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QColor, QCursor, QDesktopServices, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QVBoxLayout, QWidget

import aspetto
import canale
import finestre
import pet
from server import Server

QUI = Path(__file__).resolve().parent
PET_PREDEFINITO = QUI / "ui" / "skin" / "sharclaude.codex-pet.zip"
LATO = 72  # misura iniziale; poi la finestra prende la misura del contenuto (app.js)
POLLING_MS = 80  # ogni quanto si controlla se il cursore è sopra qualcosa di cliccabile

# Con pythonw non c'è console (su macOS: avviata in background): gli errori vanno in un log.
if sys.stderr is None or (sys.platform != "win32" and not sys.stderr.isatty()):
    canale.CARTELLA.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(canale.CARTELLA / "mascotte.log", "a", encoding="utf-8", buffering=1)

WINDOWS = sys.platform == "win32"
if WINDOWS:
    u32 = ctypes.windll.user32
    u32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    u32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    u32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    u32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u32.GetDpiForWindow.argtypes = [wintypes.HWND]
    u32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    GWL_EXSTYLE, WS_EX_TRANSPARENT = -20, 0x20
    HWND_TOPMOST = wintypes.HWND(-1)
    SWP_NOSIZE, SWP_NOACTIVATE = 0x0001, 0x0010
else:
    import mascotte_mac


class Ponte(QObject):
    """Oggetto Python visto da app.js (QWebChannel come `ponte`) e proprietario della finestra."""

    cambio = Signal()  # emesso dai thread del server, gestito nel thread dell'interfaccia

    def __init__(self, server: Server, finestra: QWidget, vista: QWebEngineView, pref: dict):
        super().__init__()
        self.server, self.finestra, self.vista = server, finestra, vista
        self.pet, self.scala, self.suoni = pref["pet"], pref["scala"], pref["suoni"]
        self.rett: list = []  # rettangoli cliccabili, in pixel CSS della finestra
        self.angolo = self._angolo_iniziale()  # angolo in basso a destra, in pixel logici: resta fermo
        self.trascino = None  # (cursore, rettangolo di partenza) mentre si trascina
        self.passante = None  # la finestra lascia passare i clic?
        self._tick_sonda = 0
        self.cambio.connect(self._invia)
        self.timer_polling = QTimer(self)
        self.timer_polling.timeout.connect(self._sonda)
        self.timer_polling.start(POLLING_MS)
        self.timer_drag = QTimer(self)
        self.timer_drag.timeout.connect(self._muovi)

    # ── Finestra ────────────────────────────────────────────────────────────────

    def hwnd(self) -> int:
        return int(self.finestra.winId())

    def dpr(self) -> float:
        return u32.GetDpiForWindow(self.hwnd()) / 96

    def _angolo_iniziale(self) -> tuple[int, int]:
        """Angolo in basso a destra: quello salvato, se cade su uno schermo."""
        try:
            destra, basso = json.loads(aspetto.FILE_POSIZIONE.read_text())
            dpr = self.finestra.devicePixelRatioF()
            punto = wintypes.POINT(round(destra * dpr) - 1, round(basso * dpr) - 1)
            if u32.MonitorFromPoint(punto, 0):  # MONITOR_DEFAULTTONULL
                return int(destra), int(basso)
        except (OSError, ValueError, TypeError):
            pass
        g = QApplication.primaryScreen().geometry()
        return g.right() + 1 - 24, g.bottom() + 1 - 72

    def _in_primo_piano(self, aggiorna_stile: bool = False) -> None:
        finestre.mantieni_sopra(self.hwnd(), aggiorna_stile=aggiorna_stile)

    def _imposta_passante(self, passante: bool) -> None:
        if passante == self.passante:
            return
        self.passante = passante
        h = self.hwnd()
        st = u32.GetWindowLongPtrW(h, GWL_EXSTYLE)
        u32.SetWindowLongPtrW(h, GWL_EXSTYLE, (st | WS_EX_TRANSPARENT) if passante else (st & ~WS_EX_TRANSPARENT))
        self._in_primo_piano(aggiorna_stile=True)

    def _sonda(self) -> None:
        """Click-through: la finestra è cliccabile solo con il cursore su mascotte, pill o card."""
        self._tick_sonda += 1
        if not self.trascino and self._tick_sonda % 6 == 0 and finestre.coperta_da_normale(self.hwnd()):
            self._in_primo_piano()
        if self.trascino or not self.rett:
            return
        p, r = wintypes.POINT(), wintypes.RECT()
        u32.GetCursorPos(ctypes.byref(p))
        u32.GetWindowRect(self.hwnd(), ctypes.byref(r))
        dpr = self.dpr()
        self._imposta_passante(not aspetto.dentro(self.rett, (p.x - r.left) / dpr, (p.y - r.top) / dpr))

    # ── Chiamate da app.js ──────────────────────────────────────────────────────

    @Slot(result=str)
    def aspetto(self) -> str:
        # pet: "" = SharClaude (pacchetto predefinito in ui/skin), "svg" = skin SVG,
        # altrimenti un pacchetto pet; se il pacchetto non si carica torna a SharClaude.
        sprite = None
        svg = ""
        if self.pet == "svg":
            try:
                svg = (QUI / "ui" / "skin" / "mascotte.svg").read_text(encoding="utf-8")
            except OSError:
                pass
        else:
            if self.pet != "":
                try:
                    sprite = pet.carica(self.pet)
                except (OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
                    print(f"pet non caricato ({self.pet}): {e}", file=sys.stderr)
                    self.pet = ""
            if sprite is None:
                try:
                    sprite = pet.carica(PET_PREDEFINITO)
                except (OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
                    print(f"pet predefinito non caricato: {e}", file=sys.stderr)
                    try:
                        svg = (QUI / "ui" / "skin" / "mascotte.svg").read_text(encoding="utf-8")
                    except OSError:
                        pass
        return json.dumps({"scala": self.scala, "sprite": sprite, "svg": svg, "suoni": self.suoni})

    @Slot(result=str)
    def stato(self) -> str:
        return json.dumps(self.server.stato_ui())

    @Slot(int, str, result=bool)
    def decidi(self, rid: int, scelta: str) -> bool:
        return self.server.decidi(rid, scelta)

    @Slot(str)
    def attiva(self, sid: str) -> None:
        """Clic sulla pill: porta in primo piano la finestra della sessione mostrata."""
        finestre.porta_avanti(self.server.finestra(sid))
        QTimer.singleShot(80, self._in_primo_piano)

    @Slot(str)
    def rettangoli(self, j: str) -> None:
        try:
            self.rett = json.loads(j)
        except ValueError:
            pass

    @Slot(int, int)
    def dimensione(self, larghezza: int, altezza: int) -> None:
        # Ancorata in basso a destra: la mascotte resta ferma, la card cresce sopra.
        dpr, (destra, basso) = self.dpr(), self.angolo
        w, h = math.ceil(larghezza * dpr), math.ceil(altezza * dpr)
        u32.SetWindowPos(self.hwnd(), HWND_TOPMOST, round(destra * dpr) - w, round(basso * dpr) - h, w, h,
                         SWP_NOACTIVATE)

    @Slot(int)
    def ruota(self, passi: int) -> None:
        """Ctrl + rotella: cambia la scala di `passi` tacche e la salva."""
        self.imposta_scala(aspetto.scala_dopo(self.scala, passi))

    def imposta_scala(self, scala: float) -> None:
        if scala != self.scala:
            self.scala = scala
            aspetto.salva_scala(scala)
            self.vista.page().runJavaScript(f"scalaUtente = {scala}; applicaScala();")

    def imposta_suoni(self, attivi: bool) -> None:
        self.suoni = bool(attivi)
        aspetto.salva_suoni(self.suoni)
        self.vista.page().runJavaScript(f"suoniAttivi = {'true' if self.suoni else 'false'};")

    def scegli_pet(self, percorso: str) -> None:
        """Menu della tray: cambia mascotte al volo. La pagina ricaricata chiede di nuovo
        aspetto e stato, quindi pill e card in corso ricompaiono da sole."""
        aspetto.salva_pet(percorso)
        if percorso != self.pet:
            self.pet = percorso
            self.vista.reload()

    @Slot()
    def trascina(self) -> None:
        """Mousedown sulla mascotte: la finestra segue il cursore finché il tasto sinistro
        resta premuto. Legge cursore e tasto da Windows, in pixel fisici. Se il tasto è già
        rilasciato (clic rapido) non parte: il trascinamento di sistema restava agganciato."""
        if self.trascino or not u32.GetAsyncKeyState(0x01) & 0x8000:  # VK_LBUTTON
            return
        p, r = wintypes.POINT(), wintypes.RECT()
        u32.GetCursorPos(ctypes.byref(p))
        u32.GetWindowRect(self.hwnd(), ctypes.byref(r))
        self.trascino = (p, r)
        self.timer_drag.start(8)

    def _muovi(self) -> None:
        p0, r0 = self.trascino
        h = self.hwnd()
        if not u32.GetAsyncKeyState(0x01) & 0x8000:
            self.timer_drag.stop()
            self.trascino = None
            r = wintypes.RECT()
            u32.GetWindowRect(h, ctypes.byref(r))
            dpr = self.dpr()
            self.angolo = (round(r.right / dpr), round(r.bottom / dpr))
            try:
                aspetto.FILE_POSIZIONE.write_text(json.dumps(self.angolo))
            except OSError:
                pass
            return
        p = wintypes.POINT()
        u32.GetCursorPos(ctypes.byref(p))
        u32.SetWindowPos(h, HWND_TOPMOST, r0.left + p.x - p0.x, r0.top + p.y - p0.y, 0, 0,
                         SWP_NOSIZE | SWP_NOACTIVATE)

    # ── Eventi del server (thread diversi da quello dell'interfaccia) ───────────

    def _invia(self) -> None:
        self.vista.page().runJavaScript(f"aggiorna({json.dumps(self.server.stato_ui())})")


class PonteMac(Ponte):
    """macOS: le stesse funzioni della finestra con Qt e AppKit (mascotte_mac.py) al posto
    di user32. Le coordinate di Qt sono già in punti logici, come i pixel CSS di app.js."""

    def dpr(self) -> float:
        return 1.0

    def _angolo_iniziale(self) -> tuple[int, int]:
        """Angolo in basso a destra: quello salvato, se cade su uno schermo."""
        try:
            destra, basso = json.loads(aspetto.FILE_POSIZIONE.read_text())
            if QGuiApplication.screenAt(QPoint(int(destra) - 1, int(basso) - 1)):
                return int(destra), int(basso)
        except (OSError, ValueError, TypeError):
            pass
        g = QApplication.primaryScreen().availableGeometry()  # senza barra dei menu e Dock
        return g.right() + 1 - 24, g.bottom() + 1 - 24

    def _in_primo_piano(self, aggiorna_stile: bool = False) -> None:
        # Il livello di una NSWindow non decade come HWND_TOPMOST su Windows 11: basta
        # rimetterlo quando Qt potrebbe averlo cambiato (avvio, menu, clic sulla pill).
        mascotte_mac.sopra_a_tutto(self.finestra)

    def _imposta_passante(self, passante: bool) -> None:
        if passante == self.passante:
            return
        self.passante = passante
        mascotte_mac.imposta_passante(self.finestra, passante)

    def _sonda(self) -> None:
        """Click-through: la finestra è cliccabile solo con il cursore su mascotte, pill o card."""
        if self.trascino or not self.rett:
            return
        p, g = QCursor.pos(), self.finestra.geometry()
        self._imposta_passante(not aspetto.dentro(self.rett, p.x() - g.x(), p.y() - g.y()))

    @Slot(int, int)
    def dimensione(self, larghezza: int, altezza: int) -> None:
        # Ancorata in basso a destra: la mascotte resta ferma, la card cresce sopra.
        destra, basso = self.angolo
        self.finestra.setGeometry(destra - larghezza, basso - altezza, larghezza, altezza)

    @Slot()
    def trascina(self) -> None:
        """Mousedown sulla mascotte: la finestra segue il cursore finché il tasto sinistro
        resta premuto. Se il tasto è già rilasciato (clic rapido) non parte."""
        if self.trascino or not mascotte_mac.tasto_sinistro_premuto():
            return
        self.trascino = (QCursor.pos(), self.finestra.pos())
        self.timer_drag.start(8)

    def _muovi(self) -> None:
        p0, w0 = self.trascino
        if not mascotte_mac.tasto_sinistro_premuto():
            self.timer_drag.stop()
            self.trascino = None
            g = self.finestra.geometry()
            self.angolo = (g.x() + g.width(), g.y() + g.height())
            try:
                aspetto.FILE_POSIZIONE.write_text(json.dumps(self.angolo))
            except OSError:
                pass
            return
        self.finestra.move(w0 + QCursor.pos() - p0)


def icona() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#6366f1"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(4, 4, 56, 56)
    p.setBrush(QColor("white"))
    p.drawEllipse(20, 24, 8, 12)
    p.drawEllipse(36, 24, 8, 12)
    p.end()
    return QIcon(pm)


def main() -> None:
    try:
        server = Server()
    except PermissionError:
        return  # la mascotte è già aperta
    prima = None if WINDOWS else mascotte_mac.app_davanti()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)  # la finestra Tool non ha voce nella barra: si esce dalla tray
    if not WINDOWS:
        mascotte_mac.prepara_app()
        mascotte_mac.restituisci_il_fuoco(app, prima)

    win = QWidget()
    win.setWindowTitle("SharClaude")
    win.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
    win.setAttribute(Qt.WA_TranslucentBackground)
    win.setAttribute(Qt.WA_ShowWithoutActivating)
    if not WINDOWS:
        win.setAttribute(Qt.WA_MacAlwaysShowToolWindow)  # il pannello resta con l'app inattiva
    lay = QVBoxLayout(win)
    lay.setContentsMargins(0, 0, 0, 0)
    vista = QWebEngineView()
    vista.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
    vista.setAttribute(Qt.WA_TranslucentBackground)
    vista.page().setBackgroundColor(Qt.transparent)
    vista.setContextMenuPolicy(Qt.NoContextMenu)
    lay.addWidget(vista)

    ponte = (Ponte if WINDOWS else PonteMac)(server, win, vista, aspetto.preferenze())
    canale_web = QWebChannel()
    canale_web.registerObject("ponte", ponte)
    vista.page().setWebChannel(canale_web)
    server.al_cambio = ponte.cambio.emit

    destra, basso = ponte.angolo
    win.resize(LATO, LATO)
    win.move(destra - LATO, basso - LATO)
    vista.loadFinished.connect(lambda _ok: ponte._in_primo_piano())
    vista.load(QUrl.fromLocalFile(str(QUI / "ui" / "index.html")))
    win.show()
    ponte._in_primo_piano()
    QTimer.singleShot(300, ponte._in_primo_piano)

    tray = QSystemTrayIcon(icona(), app)
    tray.setToolTip("SharClaude")
    menu = QMenu()
    menu.aboutToHide.connect(lambda: QTimer.singleShot(50, ponte._in_primo_piano))
    scelta = menu.addMenu("Mascotte")

    def apri_cartella_pet() -> None:
        aspetto.CARTELLA_PET.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(aspetto.CARTELLA_PET)))

    def riempi_scelta() -> None:  # rifatto a ogni apertura: vede i pacchetti aggiunti dopo
        scelta.clear()
        for nome, percorso in [("SharClaude (predefinita)", ""), ("SVG", "svg")] + aspetto.pacchetti_menu():
            a = scelta.addAction(nome, lambda p=percorso: ponte.scegli_pet(p))
            a.setCheckable(True)
            a.setChecked(percorso == ponte.pet)
        scelta.addSeparator()
        scelta.addAction("Apri la cartella delle tue skin", apri_cartella_pet)

    scelta.aboutToShow.connect(riempi_scelta)
    menu.addAction(QAction("Dimensione predefinita", menu, triggered=lambda: ponte.imposta_scala(aspetto.SCALA_PREDEFINITA)))
    azione_suoni = QAction("Suoni", menu)
    azione_suoni.setCheckable(True)
    azione_suoni.setChecked(ponte.suoni)
    azione_suoni.toggled.connect(ponte.imposta_suoni)
    menu.addAction(azione_suoni)
    menu.addAction(QAction("Esci", menu, triggered=app.quit))
    tray.setContextMenu(menu)
    tray.show()

    server.avvia()
    app.exec()
    sys.stderr and sys.stderr.flush()
    os._exit(0)  # chiude subito anche i thread del server e il processo di WebEngine


if __name__ == "__main__":
    main()
