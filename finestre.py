"""Finestra che ospita una sessione di Claude Code: la cerca il server, la porta avanti il
clic sulla pill. Stessa interfaccia su tutte le piattaforme (esiste, finestra_di,
finestra_del_client, porta_avanti); l'implementazione è in finestre_win.py (Windows) e in
finestre_mac.py (macOS).

`import finestre` restituisce direttamente il modulo della piattaforma, così i test possono
sostituirne le funzioni interne (es. finestre.antenati) e il resto del codice le vede.
"""
import sys

if sys.platform == "win32":
    import finestre_win as _modulo
else:
    import finestre_mac as _modulo

sys.modules[__name__] = _modulo
