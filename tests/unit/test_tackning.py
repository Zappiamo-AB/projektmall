"""Täckningen per testnivå och täckningsgrinden, ur LCOV-filer (beslut R8)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import tackning
from grindprojekt import installningen, kor, las_json, skriv, skriv_json

TACKNING = {
    "data": ".tackning",
    "nivaer": ["unit", "integration", "e2e"],
    "grindens_nivaer": ["unit", "integration"],
    "kallor": ["src", "scripts"],
}


def _lcov(*poster: tuple[str, list[tuple[int, int]], list[tuple[int, str]]]) -> str:
    """LCOV med en post per fil: raderna med antal körningar och grenarna med `taken`."""
    rader = []
    for fil, da, brda in poster:
        rader.append(f"SF:{fil}")
        rader += [f"DA:{rad},{antal}" for rad, antal in da]
        rader += [f"BRDA:{rad},0,{nummer},{taget}" for nummer, (rad, taget) in enumerate(brda)]
        rader.append("end_of_record")
    return "\n".join(rader) + "\n"


@pytest.fixture
def rot(tmp_path: Path) -> Path:
    installningen(tmp_path, tackning=TACKNING)
    return tmp_path


def test_andelen_raknar_rader_och_grenar(rot: Path) -> None:
    skriv(rot, ".tackning/unit.lcov", _lcov(("src/a.py", [(1, 1), (2, 0)], [(1, "1"), (1, "-")])))
    andelar = tackning.andelarna(rot, [rot / ".tackning/unit.lcov"])
    assert andelar == {"src/a.py": tackning.Andelen(2, 4)}


def test_en_rad_ar_kord_om_nagon_niva_korde_den(rot: Path) -> None:
    skriv(rot, ".tackning/unit.lcov", _lcov(("src/a.py", [(1, 1), (2, 0)], [])))
    skriv(rot, ".tackning/integration.lcov", _lcov(("src/a.py", [(1, 0), (2, 3)], [])))
    filerna = [rot / ".tackning/unit.lcov", rot / ".tackning/integration.lcov"]
    assert tackning.andelarna(rot, filerna) == {"src/a.py": tackning.Andelen(2, 2)}


def test_sokvagar_fran_en_annan_dator_blir_relativa_roten(rot: Path) -> None:
    poster = (
        (str(rot / "src/a.py"), [(1, 1)], []),
        ("/home/runner/work/projekt/scripts/b.py", [(1, 0)], []),
    )
    skriv(rot, ".tackning/unit.lcov", _lcov(*poster))
    andelar = tackning.andelarna(rot, [rot / ".tackning/unit.lcov"])
    assert set(andelar) == {"src/a.py", "scripts/b.py"}


def test_filer_utanfor_kallorna_raknas_inte(rot: Path) -> None:
    poster = (("src/a.py", [(1, 1)], []), ("tests/unit/test_a.py", [(1, 1), (2, 0)], []))
    skriv(rot, ".tackning/unit.lcov", _lcov(*poster))
    assert set(tackning.andelarna(rot, [rot / ".tackning/unit.lcov"])) == {"src/a.py"}


def test_utan_kallor_raknas_alla_filer(tmp_path: Path) -> None:
    installningen(tmp_path, tackning={**TACKNING, "kallor": []})
    skriv(tmp_path, ".tackning/unit.lcov", _lcov(("vad/som/helst.go", [(1, 1)], [])))
    andelar = tackning.andelarna(tmp_path, [tmp_path / ".tackning/unit.lcov"])
    assert set(andelar) == {"vad/som/helst.go"}


def test_procenten_har_en_decimal() -> None:
    assert tackning.Andelen(2, 3).procent == 66.7
    assert tackning.Andelen(0, 0).procent == 100.0
    assert tackning.Andelen(2, 3).text() == "66,7 %"


def test_rapporten_visar_nivaerna_totalen_och_filerna(rot: Path) -> None:
    skriv(rot, ".tackning/unit.lcov", _lcov(("src/a.py", [(1, 1), (2, 0)], [])))
    skriv(rot, ".tackning/integration.lcov", _lcov(("scripts/b.py", [(1, 1)], [])))
    resultat = kor("tackning.py", rot)
    assert resultat.returncode == 0, resultat.stderr
    assert "unit" in resultat.stdout and "src/ 50,0 %" in resultat.stdout
    assert "e2e          inte körd" in resultat.stdout
    assert "total          66,7 %" in resultat.stdout
    assert "src/a.py" in resultat.stdout and "(1 av 2)" in resultat.stdout


def test_rapporten_sager_vilka_nivaer_som_saknas_for_totalen(rot: Path) -> None:
    skriv(rot, ".tackning/unit.lcov", _lcov(("src/a.py", [(1, 1)], [])))
    resultat = kor("tackning.py", rot)
    assert "saknas: ingen data för integration" in resultat.stdout


def _grinden(rot: Path, baslinjen: float) -> tuple[int, str]:
    skriv_json(rot, "config/tackning-baslinje.json", {"total": baslinjen})
    skriv(rot, ".tackning/unit.lcov", _lcov(("src/a.py", [(1, 1), (2, 0)], [])))
    skriv(rot, ".tackning/integration.lcov", _lcov(("src/b.py", [(1, 1), (2, 1)], [])))
    resultat = kor("tackningsgrind.py", rot)
    return resultat.returncode, resultat.stdout + resultat.stderr


def test_grinden_lyckas_nar_totalen_ar_som_baslinjen(rot: Path) -> None:
    kod, text = _grinden(rot, 75.0)
    assert kod == 0
    assert "som förut" in text


def test_grinden_fallerar_nar_totalen_ar_lagre(rot: Path) -> None:
    kod, text = _grinden(rot, 80.0)
    assert kod == 1
    assert "Försämring: den totala täckningen är 75,0 % (baslinjen 80,0 %)" in text


def test_grinden_ber_om_ny_baslinje_nar_totalen_ar_hogre(rot: Path) -> None:
    kod, text = _grinden(rot, 70.0)
    assert kod == 0
    assert "Bättre" in text and "make tackningsbaslinje" in text


def test_grinden_fallerar_tydligt_nar_en_niva_saknar_data(rot: Path) -> None:
    skriv_json(rot, "config/tackning-baslinje.json", {"total": 50.0})
    skriv(rot, ".tackning/unit.lcov", _lcov(("src/a.py", [(1, 1)], [])))
    resultat = kor("tackningsgrind.py", rot)
    assert resultat.returncode == 1
    assert "integration" in resultat.stderr and ".tackning" in resultat.stderr


def test_grinden_fallerar_utan_baslinje(rot: Path) -> None:
    resultat = kor("tackningsgrind.py", rot)
    assert resultat.returncode == 1
    assert "make tackningsbaslinje" in resultat.stderr


def test_baslinjen_skrivs_med_totalen(rot: Path) -> None:
    skriv(rot, ".tackning/unit.lcov", _lcov(("src/a.py", [(1, 1), (2, 0)], [])))
    skriv(rot, ".tackning/integration.lcov", _lcov(("src/b.py", [(1, 1)], [])))
    resultat = kor("tackning.py", rot, "--skriv-baslinjen")
    assert resultat.returncode == 0, resultat.stderr
    assert las_json(rot, "config/tackning-baslinje.json") == {"total": 66.7}


def test_datakatalogen_kan_anges(rot: Path) -> None:
    skriv(rot, "annan/unit.lcov", _lcov(("src/a.py", [(1, 1)], [])))
    skriv(rot, "annan/integration.lcov", _lcov(("src/a.py", [(2, 1)], [])))
    resultat = kor("tackning.py", rot, "--data", str(rot / "annan"))
    assert "total          100,0 %" in resultat.stdout


def test_utan_avsnittet_tackning_fallerar_skriptet_tydligt(tmp_path: Path) -> None:
    installningen(tmp_path)
    resultat = kor("tackning.py", tmp_path)
    assert resultat.returncode == 1
    assert "config/grindar.json" in resultat.stderr and "tackning" in resultat.stderr


@pytest.mark.parametrize("innehall", ["", _lcov(("app/src/a.py", [(1, 1)], []))])
def test_grinden_fallerar_nar_grindens_nivaer_saknar_rader(rot: Path, innehall: str) -> None:
    """En tom LCOV-fil, eller filer utanför källorna, får inte bli 100 % täckning."""
    skriv_json(rot, "config/tackning-baslinje.json", {"total": 50.0})
    skriv(rot, ".tackning/unit.lcov", innehall)
    skriv(rot, ".tackning/integration.lcov", innehall)
    resultat = kor("tackningsgrind.py", rot)
    assert resultat.returncode == 1
    assert "inga rader" in resultat.stderr
