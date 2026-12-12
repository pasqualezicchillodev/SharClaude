"""Caricamento dei pacchetti pet di Codex (pet.py)."""
import io
import json
import zipfile
from pathlib import Path

import pytest
from PIL import Image

import pet


def _griglia(conti, cella=(12, 13)):
    """Griglia 8 x len(conti) trasparente con `conti[r]` celle piene da sinistra nella riga r.
    La cella 12x13 ha le proporzioni di quella vera, 192x208."""
    w, h = cella
    img = Image.new("RGBA", (w * pet.COLONNE, h * len(conti)), (0, 0, 0, 0))
    for r, n in enumerate(conti):
        for c in range(n):
            img.putpixel((c * w + 1, r * h + 1), (255, 0, 0, 255))
    return img


def _zip(tmp_path, conti, info=None):
    buf = io.BytesIO()
    _griglia(conti).save(buf, "PNG")
    z = tmp_path / "prova.codex-pet.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("pet.json", json.dumps({"id": "prova", "spritesheetPath": "s.png", **(info or {})}))
        f.writestr("s.png", buf.getvalue())
    return z


def test_conta_fotogrammi_per_riga():
    conti = [6, 8, 8, 4, 5, 8, 6, 6, 0]
    assert pet.conta_fotogrammi(_griglia(conti)) == [6, 8, 8, 4, 5, 8, 6, 6, 1]


def test_carica_zip(tmp_path):
    a = pet.carica(_zip(tmp_path, [6, 8, 8, 4, 5, 8, 6, 6, 6], {"displayName": "Prova"}))
    assert a["nome"] == "Prova" and a["cella"] == [12, 13] and a["righe"] == 9
    assert a["url"].startswith("data:image/png;base64,")
    assert a["stati"]["attesa"] == {"riga": 3, "fotogrammi": 4, "ripete": True}
    assert a["stati"]["errore"]["ripete"] is False


@pytest.mark.parametrize("info", [{"spriteVersionNumber": 2}, {}])  # con la versione, o dall'altezza
def test_formato_v2_con_11_righe(tmp_path, info):
    a = pet.carica(_zip(tmp_path, [7, 8, 8, 4, 5, 8, 6, 6, 6, 8, 8], info))
    assert a["righe"] == 11 and a["cella"] == [12, 13]
    assert a["stati"]["pronto"] == {"riga": 0, "fotogrammi": 7, "ripete": True}
    assert a["stati"]["lavoro"]["riga"] == 7


def test_griglia_senza_le_righe_degli_stati(tmp_path):
    with pytest.raises(ValueError):  # mascotte.pyw la intercetta e torna all'aspetto predefinito
        pet.carica(_zip(tmp_path, [6, 8, 8, 4, 5]))


@pytest.mark.parametrize("file, nome", [
    ("sharclaude", "SharClaude"),
    ("sharclaude-cyberdev", "SharClaude CyberDev"),
    ("sharclaude-mecha", "SharClaude Mecha"),
])
def test_pacchetti_inclusi_validi(file, nome):
    d = pet.carica(Path(__file__).resolve().parent.parent / "ui" / "skin" / f"{file}.codex-pet.zip")
    assert d["tipo"] == "sprite"
    assert d["nome"] == nome
    assert d["colonne"] == 8 and d["righe"] == 9
    assert d["cella"] == [192, 208]
    for stato in pet.RIGHE_STATO:
        assert d["stati"][stato]["fotogrammi"] >= 4
