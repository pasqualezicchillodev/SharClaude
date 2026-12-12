"""macOS: la finestra della mascotte con AppKit (pyobjc), al posto di user32 su Windows.

Sempre sopra, anche sulle app a tutto schermo e su tutte le scrivanie (Spaces), senza
icona nel Dock, click-through e senza mai prendere il fuoco: un clic sulla card non
toglie la tastiera al terminale.
"""
import AppKit
import objc
from PySide6.QtCore import Qt, QTimer

# Le app a tutto schermo stanno in uno Space loro: FullScreenAuxiliary ci fa entrare la
# finestra, CanJoinAllSpaces la porta su ogni scrivania, Stationary la tiene ferma in
# Mission Control, IgnoresCycle la toglie da Cmd+` .
COMPORTAMENTO = (
    AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces
    | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
    | AppKit.NSWindowCollectionBehaviorStationary
    | AppKit.NSWindowCollectionBehaviorIgnoresCycle
)
LIVELLO = AppKit.NSStatusWindowLevel  # sopra le finestre normali e quelle "floating"
RESTITUZIONE_MS = 3000  # all'avvio, per quanto tempo si ridà il fuoco a chi l'aveva


def nswindow(widget):
    """La NSWindow (per Qt.Tool una NSPanel) dietro un QWidget: winId() è la sua NSView."""
    return objc.objc_object(c_void_p=int(widget.winId())).window()


def app_davanti():
    """L'app che ha il fuoco ora (prima di creare la QApplication)."""
    return AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()


def prepara_app() -> None:
    """Nessuna icona nel Dock né in Cmd+Tab: resta l'icona nella barra dei menu."""
    AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)


def restituisci_il_fuoco(app, prima) -> None:
    """Qt attiva l'app all'avvio; macOS lo concede se l'avvio viene dall'app davanti (es. il
    Terminale). Se succede nei primi secondi, il fuoco torna a chi l'aveva."""
    if prima is None or prima.processIdentifier() == AppKit.NSRunningApplication.currentApplication().processIdentifier():
        return

    attivo = [True]

    def cambio(stato) -> None:
        if attivo[0] and stato == Qt.ApplicationActive:
            prima.activateWithOptions_(0)
            fine()

    def fine() -> None:
        if attivo[0]:
            attivo[0] = False
            app.applicationStateChanged.disconnect(cambio)

    app.applicationStateChanged.connect(cambio)
    QTimer.singleShot(RESTITUZIONE_MS, fine)


def sopra_a_tutto(widget) -> None:
    """Livello, Spaces e pannello che non attiva l'app. Idempotente: si può richiamare
    quando Qt potrebbe aver rimesso i suoi valori."""
    w = nswindow(widget)
    if w is None:
        return
    w.setLevel_(LIVELLO)
    w.setCollectionBehavior_(COMPORTAMENTO)
    w.setHidesOnDeactivate_(False)  # Qt.Tool è un pannello: sparirebbe con l'app inattiva
    if w.isKindOfClass_(AppKit.NSPanel):
        # Il clic non attiva l'app: il fuoco resta al terminale.
        w.setStyleMask_(w.styleMask() | AppKit.NSWindowStyleMaskNonactivatingPanel)


def imposta_passante(widget, passante: bool) -> None:
    """Click-through: con True i clic passano alle finestre sotto (come WS_EX_TRANSPARENT)."""
    w = nswindow(widget)
    if w is not None:
        w.setIgnoresMouseEvents_(passante)


def tasto_sinistro_premuto() -> bool:
    """Stato reale del tasto sinistro (come GetAsyncKeyState): non serve nessun permesso."""
    return bool(AppKit.NSEvent.pressedMouseButtons() & 1)
