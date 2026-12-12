"""Verifica gli asset audio in ui/suoni/ e i riferimenti in ui/app.js."""
import re
import wave
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
CARTELLA_SUONI = RADICE / "ui" / "suoni"
SUONI_ATTESI = (
    "card_perm",
    "card_question",
    "allow",
    "deny",
    "option_select",
    "focus_terminal",
    "done",
    "error",
    "toggle_pill",
    "resize_tick",
)


def test_file_wav_validi_e_completi():
    for nome in SUONI_ATTESI:
        percorso = CARTELLA_SUONI / f"{nome}.wav"
        assert percorso.is_file(), f"Manca {percorso}"
        with wave.open(str(percorso), "rb") as w:
            assert w.getnchannels() == 2
            assert w.getframerate() == 48000
            assert w.getsampwidth() == 2
            assert w.getnframes() > 0


def test_chiamate_suona_in_app_js_hanno_il_file():
    js = (RADICE / "ui" / "app.js").read_text(encoding="utf-8")
    nomi = re.findall(r'\bsuona\(\s*["\']([a-z0-9_]+)["\']\s*\)', js)
    nomi += re.findall(r'\bdecidi\(\s*["\'][^"\']+["\']\s*,\s*["\']([a-z0-9_]+)["\']\s*\)', js)
    assert nomi, "Nessuna chiamata suona(...) o decidi(..., suono) trovata in ui/app.js"
    for nome in nomi:
        assert (CARTELLA_SUONI / f"{nome}.wav").is_file(), f"Suono mancante per {nome}"
