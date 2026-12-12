"""Logica non grafica della finestra (aspetto.py): scala, hit test, preferenze."""
import json

import aspetto


def test_scala_limitata_e_a_passi_del_10_per_cento():
    assert aspetto.limita_scala(0.1) == 0.5 and aspetto.limita_scala(99) == 8.0
    assert aspetto.scala_dopo(1.5, 1) == 1.65
    assert aspetto.scala_dopo(1.5, -1) == 1.36
    assert aspetto.scala_dopo(7.9, 3) == 8.0 and aspetto.scala_dopo(0.52, -3) == 0.5


def test_dentro_i_rettangoli():
    r = [[0, 0, 10, 10], [20, 20, 30, 40]]
    assert aspetto.dentro(r, 5, 5) and aspetto.dentro(r, 25, 40)
    assert not aspetto.dentro(r, 15, 15) and not aspetto.dentro([], 0, 0)


def test_preferenze_salvate_e_riletture(tmp_path, monkeypatch):
    monkeypatch.setattr(aspetto, "FILE_ASPETTO", tmp_path / "aspetto.json")
    monkeypatch.setattr(aspetto.canale, "CARTELLA", tmp_path)
    assert aspetto.preferenze([]) == {"pet": "", "scala": 2.25, "suoni": True}
    assert aspetto.preferenze(["--scala", "20"])["scala"] == 8.0
    aspetto.salva_scala(2.2)  # salvata dalla rotella: non perde le altre chiavi
    assert aspetto.preferenze([])["scala"] == 2.2
    aspetto.preferenze(["--pet", "svg"])
    assert json.loads((tmp_path / "aspetto.json").read_text()) == {"scala": 2.2, "pet": "svg"}
    assert aspetto.preferenze(["--pet", "SharClaude"])["pet"] == ""  # "" = SharClaude, la predefinita
    assert aspetto.preferenze(["--scala", "x"])["scala"] == 2.2  # valore non valido ignorato


def test_pacchetti_e_scelta_salvata(tmp_path, monkeypatch):
    monkeypatch.setattr(aspetto, "FILE_ASPETTO", tmp_path / "aspetto.json")
    monkeypatch.setattr(aspetto.canale, "CARTELLA", tmp_path)
    for f in ("zeta.codex-pet.zip", "alfa.codex-pet.zip", "altro.zip"):
        (tmp_path / f).write_bytes(b"")
    pk = aspetto.pacchetti(tmp_path)
    assert [n for n, _ in pk] == ["alfa", "zeta"]
    assert aspetto.pacchetti(tmp_path / "manca") == []

    aspetto.salva_scala(2.0)
    aspetto.salva_pet(pk[1][1])
    assert aspetto.preferenze([]) == {"pet": pk[1][1], "scala": 2.0, "suoni": True}
    aspetto.salva_pet("")
    assert aspetto.preferenze([])["pet"] == ""


def test_preferenze_suoni_salvate_e_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(aspetto, "FILE_ASPETTO", tmp_path / "aspetto.json")
    monkeypatch.setattr(aspetto.canale, "CARTELLA", tmp_path)
    aspetto.salva_pet("svg")
    aspetto.salva_scala(1.8)
    aspetto.salva_suoni(False)
    assert aspetto.preferenze([]) == {"pet": "svg", "scala": 1.8, "suoni": False}
    aspetto.salva_suoni(True)
    assert aspetto.preferenze([]) == {"pet": "svg", "scala": 1.8, "suoni": True}
    for valore_non_valido in ("si", 123):
        (tmp_path / "aspetto.json").write_text(json.dumps({"pet": "svg", "scala": 1.8, "suoni": valore_non_valido}))
        assert aspetto.preferenze([])["suoni"] is True


def test_pacchetti_include_cartelle_estratte_e_ordina(tmp_path):
    (tmp_path / "zeta.codex-pet.zip").write_bytes(b"")
    (tmp_path / "Alfa.codex-pet.zip").write_bytes(b"")
    (tmp_path / "altro.zip").write_bytes(b"")
    beta = tmp_path / "BetaPet"
    beta.mkdir()
    (beta / "pet.json").write_text("{}", encoding="utf-8")
    (tmp_path / "vuota").mkdir()
    assert [n for n, _ in aspetto.pacchetti(tmp_path)] == ["Alfa", "BetaPet", "zeta"]


def test_menu_unisce_pacchetti_inclusi_e_dell_utente(tmp_path):
    inclusi = [n for n, _ in aspetto.pacchetti_menu(tmp_path / "manca")]
    assert inclusi == ["sharclaude-cyberdev", "sharclaude-mecha"]  # sharclaude ha già la sua voce nel menu

    for f in ("alfa.codex-pet.zip", "sharclaude-mecha.codex-pet.zip"):
        (tmp_path / f).write_bytes(b"")
    pk = aspetto.pacchetti_menu(tmp_path)
    assert [n for n, _ in pk] == ["sharclaude-cyberdev", "alfa", "sharclaude-mecha"]
    assert dict(pk)["sharclaude-mecha"] == str((tmp_path / "sharclaude-mecha.codex-pet.zip").resolve())
