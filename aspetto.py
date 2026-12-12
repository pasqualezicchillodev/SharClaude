"""Logica non grafica della finestra: preferenze di aspetto, scala, hit test dei rettangoli."""
import json
import sys
from pathlib import Path

import canale

FILE_POSIZIONE = canale.CARTELLA / "posizione.json"
FILE_ASPETTO = canale.CARTELLA / "aspetto.json"
# shortcut: cartella fissa dei pacchetti pet; se serve altrove, renderla una preferenza.
CARTELLA_PET = Path.home() / "Documents" / "mascotte-skins"
CARTELLA_INCLUSI = Path(__file__).resolve().parent / "ui" / "skin"
SCALA_PREDEFINITA = 2.25
SUONI_PREDEFINITI = True
SCALA_MIN, SCALA_MAX = 0.5, 8.0
PASSO_SCALA = 1.1  # un "tacca" della rotella = +-10%


def limita_scala(scala: float) -> float:
    return round(min(max(scala, SCALA_MIN), SCALA_MAX), 2)


def scala_dopo(scala: float, passi: int) -> float:
    """Scala dopo `passi` tacche (positivi = più grande), limitata a SCALA_MIN..SCALA_MAX."""
    return limita_scala(scala * PASSO_SCALA**passi)


def dentro(rettangoli, x: float, y: float) -> bool:
    """True se (x, y) cade in uno dei rettangoli [sinistra, alto, destra, basso]."""
    return any(l <= x <= r and t <= y <= b for l, t, r, b in rettangoli)


def _leggi() -> dict:
    try:
        pref = json.loads(FILE_ASPETTO.read_text())
        return pref if isinstance(pref, dict) else {}
    except (OSError, ValueError):
        return {}


def _scrivi(pref: dict) -> None:
    canale.CARTELLA.mkdir(parents=True, exist_ok=True)
    FILE_ASPETTO.write_text(json.dumps(pref))


def salva_scala(scala: float) -> None:
    """Salva la scala in aspetto.json senza toccare le altre chiavi."""
    try:
        _scrivi({**_leggi(), "scala": scala})
    except OSError:
        pass


def salva_pet(percorso: str) -> None:
    """Salva l'aspetto scelto ("" = SharClaude, "svg" = skin SVG, altrimenti il percorso di un
    pacchetto pet) senza toccare le altre chiavi."""
    try:
        _scrivi({**_leggi(), "pet": percorso})
    except OSError:
        pass


def salva_suoni(attivi: bool) -> None:
    """Salva la preferenza audio in aspetto.json senza toccare le altre chiavi."""
    try:
        _scrivi({**_leggi(), "suoni": bool(attivi)})
    except OSError:
        pass


def pacchetti(cartella: Path | None = None) -> list[tuple[str, str]]:
    """Pacchetti pet di Codex nella cartella: (nome, percorso), zip o cartelle estratte."""
    trovati: list[tuple[str, str]] = []
    try:
        voci = list((cartella or CARTELLA_PET).iterdir())
    except OSError:
        return []
    for p in voci:
        if p.is_file() and p.name.endswith(".codex-pet.zip"):
            trovati.append((p.name.removesuffix(".codex-pet.zip"), str(p.resolve())))
        elif p.is_dir() and (p / "pet.json").is_file():
            trovati.append((p.name, str(p.resolve())))
    return sorted(trovati, key=lambda item: item[0].lower())


def pacchetti_menu(cartella: Path | None = None) -> list[tuple[str, str]]:
    """Pacchetti inclusi nel progetto (tranne SharClaude, che nel menu ha la sua voce) e poi
    quelli dell'utente; a parità di nome resta quello dell'utente."""
    utente = pacchetti(cartella)
    esclusi = {"sharclaude"} | {nome for nome, _ in utente}
    return [p for p in pacchetti(CARTELLA_INCLUSI) if p[0] not in esclusi] + utente


def preferenze(argv: list[str] | None = None) -> dict:
    """Aspetto scelto da riga di comando, ricordato in aspetto.json per gli avvii successivi.
    `--pet <zip o cartella>`: pacchetto pet di Codex; `--pet svg`: skin SVG di ui/skin;
    `--pet sharclaude`: SharClaude, la mascotte predefinita (ui/skin/sharclaude.codex-pet.zip).
    `--scala <numero>`: dimensione della mascotte (1 = misura originale, predefinita 2.25)."""
    argv = sys.argv[1:] if argv is None else argv
    pref, cambiate = _leggi(), False
    if "--pet" in argv[:-1]:
        scelta = argv[argv.index("--pet") + 1]
        nome = scelta.lower()
        pref["pet"] = "" if nome == "sharclaude" else "svg" if nome == "svg" else str(Path(scelta).resolve())
        cambiate = True
    if "--scala" in argv[:-1]:
        try:
            pref["scala"] = limita_scala(float(argv[argv.index("--scala") + 1]))
            cambiate = True
        except ValueError:
            pass
    if cambiate:
        _scrivi(pref)
    try:
        scala = limita_scala(float(pref.get("scala", SCALA_PREDEFINITA)))
    except (TypeError, ValueError):
        scala = SCALA_PREDEFINITA
    suoni = pref["suoni"] if isinstance(pref.get("suoni"), bool) else SUONI_PREDEFINITI
    return {"pet": str(pref.get("pet") or ""), "scala": scala, "suoni": suoni}
