"""Aspetto "a sprite": carica un pacchetto pet di Codex (.codex-pet.zip o cartella).

Il pacchetto ha pet.json (con spritesheetPath) e una griglia di 8 colonne di celle 192x208.
Le righe 0-8 sono, nell'ordine: fermo, corsa a destra, corsa a sinistra, saluto, salto,
errore, attesa, lavoro, revisione. Ogni riga ha da 1 a 8 fotogrammi, a sinistra.
Formato v1 (1536x1872): 9 righe. Formato v2 (spriteVersionNumber 2 in pet.json,
1536x2288): 11 righe; le righe 9-10 hanno le direzioni dello sguardo e qui non servono.
"""
import base64
import io
import json
import zipfile
from pathlib import Path

from PIL import Image

COLONNE, RIGHE = 8, 9
CELLA = (192, 208)  # uguale nelle due versioni del formato
RIGHE_VERSIONE = {1: 9, 2: 11}
# Stato della mascotte -> (riga della griglia, ripete?). Le righe che non ripetono
# si fermano sull'ultimo fotogramma.
RIGHE_STATO = {
    "pronto": (0, True),   # fermo
    "lavoro": (7, True),   # lavoro
    "attesa": (3, True),   # saluto: ti chiama
    "finito": (4, False),  # salto
    "errore": (5, False),  # errore
}
MIME = {".webp": "image/webp", ".png": "image/png", ".gif": "image/gif"}


def _leggi(percorso: Path) -> tuple[dict, bytes, str]:
    """pet.json, byte della griglia ed estensione, da uno zip o da una cartella."""
    if percorso.is_dir():
        info = json.loads((percorso / "pet.json").read_text(encoding="utf-8"))
        nome = info.get("spritesheetPath", "spritesheet.webp")
        return info, (percorso / nome).read_bytes(), Path(nome).suffix.lower()
    with zipfile.ZipFile(percorso) as z:
        info = json.loads(z.read("pet.json").decode("utf-8"))
        nome = info.get("spritesheetPath", "spritesheet.webp")
        return info, z.read(nome), Path(nome).suffix.lower()


def righe_griglia(info: dict, img: Image.Image) -> int:
    """Righe della griglia: dalla versione in pet.json; senza versione, dall'altezza
    dell'immagine, perché le celle hanno sempre le proporzioni 192x208."""
    alta = img.width / COLONNE * CELLA[1] / CELLA[0]
    return RIGHE_VERSIONE.get(info.get("spriteVersionNumber")) or max(round(img.height / alta), 1)


def conta_fotogrammi(img: Image.Image, righe: int = RIGHE) -> list[int]:
    """Per ogni riga, quante celle consecutive da sinistra non sono vuote (almeno 1)."""
    img = img.convert("RGBA")
    w, h = img.width // COLONNE, img.height // righe
    alfa = img.getchannel("A")
    conti = []
    for r in range(righe):
        n = 0
        while n < COLONNE and alfa.crop((n * w, r * h, (n + 1) * w, (r + 1) * h)).getbbox():
            n += 1
        conti.append(max(n, 1))
    return conti


def carica(percorso: str | Path) -> dict:
    """Descrizione dell'aspetto per app.js: immagine come data URL, misura cella, animazioni."""
    info, dati, est = _leggi(Path(percorso))
    img = Image.open(io.BytesIO(dati))
    righe = righe_griglia(info, img)
    if righe <= max(r for r, _ in RIGHE_STATO.values()):
        raise ValueError(f"griglia di {righe} righe: servono almeno le righe 0-7")
    conti = conta_fotogrammi(img, righe)
    return {
        "tipo": "sprite",
        "nome": info.get("displayName") or info.get("id", ""),
        "url": f"data:{MIME.get(est, 'image/webp')};base64,{base64.b64encode(dati).decode()}",
        "colonne": COLONNE,
        "righe": righe,
        "cella": [img.width // COLONNE, img.height // righe],
        "stati": {s: {"riga": r, "fotogrammi": conti[r], "ripete": rip} for s, (r, rip) in RIGHE_STATO.items()},
    }
