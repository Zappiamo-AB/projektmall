"""Arkitekturmåtten och arkitekturgrinden: beroendena från adaptern, dubbletterna och
historiken (beslut R8)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import arkitekturmatt
from grindprojekt import (
    adapter_som_misslyckas,
    adapter_som_skriver,
    installningen,
    kor,
    las_json,
    skriv,
    skriv_json,
)

BEROENDEN = {
    "ingangar": ["bokning", "mejl"],
    "bokning": ["gemensamt"],
    "mejl": ["bokning", "gemensamt"],
    "gemensamt": [],
}

FALSK_JSCPD = """
import json, sys
from pathlib import Path
argument = sys.argv[1:]
ut = Path(argument[argument.index("--output") + 1])
block = json.loads(Path({block!r}).read_text(encoding="utf-8"))
(ut / "jscpd-report.json").write_text(json.dumps({{"duplicates": block}}), encoding="utf-8")
Path({anrop!r}).write_text(json.dumps(argument), encoding="utf-8")
"""


def _git(rot: Path, *argument: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=Prov", "-c", "user.email=prov@example.com", *argument],
        cwd=rot,
        check=True,
        capture_output=True,
    )


def _block(forsta: str, andra: str) -> dict[str, Any]:
    def sida(fil: str, start: int) -> dict[str, Any]:
        return {"name": fil, "startLoc": {"line": start}, "endLoc": {"line": start + 9}}

    return {"firstFile": sida(forsta, 1), "secondFile": sida(andra, 20)}


def _projekt(
    rot: Path,
    beroenden: dict[str, list[str]] | None = None,
    block: list[dict[str, Any]] | None = None,
    kataloger: list[str] | None = None,
) -> Path:
    """Ett projekt med git, kontexterna under `src/exempel/` och en falsk jscpd."""
    for kontext in BEROENDEN:
        skriv(rot, f"src/exempel/{kontext}/__init__.py", "")
    blockfil = skriv_json(rot, "jscpd/block.json", block or [])
    jscpd = skriv(
        rot,
        "jscpd/jscpd.py",
        FALSK_JSCPD.format(block=str(blockfil), anrop=str(rot / "jscpd/anrop.json")),
    )
    installningen(
        rot,
        arkitektur={
            "kontexter": "src/exempel",
            "kompositionsrot": "ingangar",
            "beroenden": adapter_som_skriver(
                rot, "beroenden", {"beroenden": beroenden or BEROENDEN}
            ),
            "dubbletter": {
                "kataloger": ["src"] if kataloger is None else kataloger,
                "format": ["python"],
                "filandelser": [".py"],
                "jscpd": [sys.executable, str(jscpd)],
            },
        },
    )
    _git(rot, "init", "-q")
    _git(rot, "add", ".")
    _git(rot, "commit", "-q", "-m", "start")
    return rot


def _rapporten(rot: Path) -> dict[str, Any]:
    resultat = kor("arkitekturmatt.py", rot)
    assert resultat.returncode == 0, resultat.stderr
    return json.loads(resultat.stdout)


def test_strukturen_har_fan_in_fan_out_och_instabilitet(tmp_path: Path) -> None:
    rapporten = _rapporten(_projekt(tmp_path))
    assert rapporten["kontexter"]["bokning"] == {
        "fan_in": ["mejl"],
        "fan_out": ["gemensamt"],
        "instabilitet": 0.5,
    }
    assert rapporten["kontexter"]["gemensamt"]["instabilitet"] == 0.0
    assert "ingangar" not in rapporten["kontexter"]
    assert rapporten["ingangar"] == {"importerar": ["bokning", "mejl"]}
    assert rapporten["cykler"] == []


def test_kontexterna_som_anvander_en_kontext_direkt_och_indirekt(tmp_path: Path) -> None:
    rapporten = _rapporten(_projekt(tmp_path))
    assert rapporten["publicerade_moduler"]["gemensamt"] == {
        "direkt": ["bokning", "mejl"],
        "indirekt": [],
    }
    assert rapporten["publicerade_moduler"]["bokning"] == {"direkt": ["mejl"], "indirekt": []}


def test_cyklerna_ar_grupper_av_kontexter_som_nar_varandra() -> None:
    beroenden = {"a": {"b"}, "b": {"c"}, "c": {"a"}, "d": {"a"}}
    assert arkitekturmatt.strukturen(beroenden, None)["cykler"] == [["a", "b", "c"]]


def _grinden(rot: Path) -> tuple[int, str]:
    resultat = kor("arkitekturgrind.py", rot)
    return resultat.returncode, resultat.stdout + resultat.stderr


def _med_baslinje(rot: Path) -> Path:
    resultat = kor("arkitekturmatt.py", rot, "--skriv-baslinjen")
    assert resultat.returncode == 0, resultat.stderr
    return rot


def _nya_beroenden(rot: Path, beroenden: dict[str, list[str]]) -> None:
    skriv_json(rot, "adaptrar/beroenden.json", {"beroenden": beroenden})


def test_grinden_lyckas_nar_inget_har_andrats(tmp_path: Path) -> None:
    kod, text = _grinden(_med_baslinje(_projekt(tmp_path)))
    assert kod == 0
    assert "inga försämringar mot baslinjen" in text


def test_grinden_fallerar_vid_en_ny_cykel(tmp_path: Path) -> None:
    rot = _med_baslinje(_projekt(tmp_path))
    _nya_beroenden(rot, {**BEROENDEN, "gemensamt": ["mejl"]})
    kod, text = _grinden(rot)
    assert kod == 1
    assert "Försämring: ny cykel mellan kontexterna bokning, gemensamt, mejl" in text


def test_grinden_fallerar_vid_ny_fan_out(tmp_path: Path) -> None:
    rot = _med_baslinje(_projekt(tmp_path))
    _nya_beroenden(rot, {**BEROENDEN, "bokning": ["gemensamt", "mejl"]})
    kod, text = _grinden(rot)
    assert kod == 1
    assert "Försämring: bokning har fan-out 2 (baslinjen 1), nya som den beror på: mejl" in text


def test_grinden_fallerar_vid_en_ny_kontext(tmp_path: Path) -> None:
    rot = _med_baslinje(_projekt(tmp_path))
    _nya_beroenden(rot, {**BEROENDEN, "betalning": []})
    kod, text = _grinden(rot)
    assert kod == 1
    assert "Försämring: kontexten betalning finns inte i baslinjen" in text


def test_grinden_sager_vad_som_blev_battre(tmp_path: Path) -> None:
    rot = _med_baslinje(_projekt(tmp_path))
    _nya_beroenden(rot, {**BEROENDEN, "mejl": ["gemensamt"]})
    kod, text = _grinden(rot)
    assert kod == 0
    assert "Bättre: mejl har fan-out 1 (baslinjen 2)" in text
    assert "make arkitekturbaslinje" in text


def test_grinden_fallerar_utan_baslinje(tmp_path: Path) -> None:
    kod, text = _grinden(_projekt(tmp_path))
    assert kod == 1
    assert "make arkitekturbaslinje" in text


def test_en_adapter_som_misslyckas_ger_ett_tydligt_fel(tmp_path: Path) -> None:
    rot = _projekt(tmp_path)
    installning = las_json(rot, "config/grindar.json")
    installning["arkitektur"]["beroenden"] = adapter_som_misslyckas(rot, "trasig")
    skriv_json(rot, "config/grindar.json", installning)
    resultat = kor("arkitekturmatt.py", rot)
    assert resultat.returncode == 1
    assert "gick sönder" in resultat.stderr


def test_ett_beroende_till_en_okand_kontext_ar_ett_fel(tmp_path: Path) -> None:
    rot = _projekt(tmp_path, beroenden={"bokning": ["finns_inte"]})
    resultat = kor("arkitekturmatt.py", rot)
    assert resultat.returncode == 1
    assert "finns_inte" in resultat.stderr


# --- Dubbletterna -------------------------------------------------------------


def test_dubbletterna_raknas_per_filpar_med_jscpd(tmp_path: Path) -> None:
    rot = tmp_path
    block = [_block(str(rot / "src/exempel/mejl/a.py"), str(rot / "src/exempel/bokning/b.py"))]
    rapporten = _rapporten(_projekt(rot, block=block))
    assert rapporten["dubbletter"]["par"] == [
        {"filer": ["src/exempel/bokning/b.py", "src/exempel/mejl/a.py"], "antal_block": 1}
    ]
    anropet = las_json(rot, "jscpd/anrop.json")
    assert "--format" in anropet and anropet[anropet.index("--format") + 1] == "python"
    assert str(rot / "src") in anropet


def test_ett_nytt_filpar_med_dubbletter_faller_grinden(tmp_path: Path) -> None:
    rot = _med_baslinje(_projekt(tmp_path))
    block = [_block(str(rot / "src/exempel/mejl/a.py"), str(rot / "src/exempel/bokning/b.py"))]
    skriv_json(rot, "jscpd/block.json", block)
    kod, text = _grinden(rot)
    assert kod == 1
    assert "Försämring: dubblett mellan src/exempel/bokning/b.py och src/exempel/mejl/a.py" in text


def test_utan_kataloger_for_dubbletter_kors_inte_jscpd(tmp_path: Path) -> None:
    rot = _projekt(tmp_path, kataloger=[])
    assert _rapporten(rot)["dubbletter"]["par"] == []
    assert not (rot / "jscpd/anrop.json").exists()


def test_en_kommentar_som_gommer_dubbletter_faller_grinden(tmp_path: Path) -> None:
    rot = _med_baslinje(_projekt(tmp_path))
    skriv(rot, "src/exempel/mejl/a.py", "# jscpd:ignore-start\nx = 1\n")
    kod, text = _grinden(rot)
    assert kod == 1
    assert "src/exempel/mejl/a.py:1 har jscpd:ignore" in text


# --- Historiken --------------------------------------------------------------


def _andra_ihop(rot: Path, filer: list[str], ganger: int) -> None:
    for gang in range(ganger):
        for fil in filer:
            skriv(rot, fil, f"# ändring {gang}\n")
        _git(rot, "add", ".")
        _git(rot, "commit", "-q", "-m", f"ändring {gang}")


def test_filer_i_olika_kontexter_som_andras_ihop_blir_ett_par(tmp_path: Path) -> None:
    rot = _projekt(tmp_path)
    _andra_ihop(rot, ["src/exempel/mejl/a.py", "src/exempel/bokning/b.py"], 5)
    paren = _rapporten(rot)["historik"]["par"]
    assert paren == [
        {"filer": ["src/exempel/bokning/b.py", "src/exempel/mejl/a.py"], "antal_commits": 5}
    ]


def test_kompositionsroten_och_samma_kontext_ger_inga_par(tmp_path: Path) -> None:
    rot = _projekt(tmp_path)
    _andra_ihop(rot, ["src/exempel/ingangar/a.py", "src/exempel/mejl/b.py"], 5)
    _andra_ihop(rot, ["src/exempel/mejl/c.py", "src/exempel/mejl/d.py"], 5)
    assert _rapporten(rot)["historik"]["par"] == []


def test_avbockningarna_raknas_inte(tmp_path: Path) -> None:
    rot = _projekt(tmp_path)
    for gang in range(5):
        skriv(rot, "src/exempel/mejl/a.py", f"# {gang}\n")
        skriv(rot, "src/exempel/bokning/b.py", f"# {gang}\n")
        _git(rot, "add", ".")
        _git(rot, "commit", "-q", "-m", f"chore(tasks): bocka av {gang}")
    assert _rapporten(rot)["historik"]["par"] == []


def test_ofta_andrade_testfiler_foljer_omradenas_monster(tmp_path: Path) -> None:
    rot = _projekt(tmp_path)
    skriv_json(rot, ".claude/omraden.json", {"tester": ["**/*_test.go"]})
    skriv_json(rot, "config/arkitektur-baslinje.json", {"historik": {"min_commits_testfil": 3}})
    _andra_ihop(rot, ["internal/mejl/mejl_test.go", "tests/unit/test_x.py"], 3)
    rapporten = _rapporten(rot)
    assert rapporten["historik"]["ofta_andrade_testfiler"] == [
        {"fil": "internal/mejl/mejl_test.go", "antal_commits": 3}
    ]


def test_ett_nytt_par_faller_grinden(tmp_path: Path) -> None:
    rot = _med_baslinje(_projekt(tmp_path))
    _andra_ihop(rot, ["src/exempel/mejl/a.py", "src/exempel/bokning/b.py"], 5)
    kod, text = _grinden(rot)
    assert kod == 1
    assert "ligger i olika kontexter och har ändrats i samma commit 5 gånger" in text


def test_baslinjen_behaller_trosklarna(tmp_path: Path) -> None:
    rot = _projekt(tmp_path)
    skriv_json(
        rot,
        "config/arkitektur-baslinje.json",
        {"dubbletter": {"min_tokens": 70}, "historik": {"fonster": 50, "min_commits_par": 3}},
    )
    _med_baslinje(rot)
    baslinjen = las_json(rot, "config/arkitektur-baslinje.json")
    assert baslinjen["dubbletter"]["min_tokens"] == 70
    assert baslinjen["historik"]["fonster"] == 50
    assert baslinjen["historik"]["min_commits_par"] == 3
    assert "andringsfrekvens" not in baslinjen["historik"]


def test_en_grund_klon_ger_ett_tydligt_fel(tmp_path: Path) -> None:
    kalla = _projekt(tmp_path / "kalla")
    _andra_ihop(kalla, ["src/exempel/mejl/a.py"], 2)
    klon = tmp_path / "klon"
    subprocess.run(
        ["git", "clone", "-q", "--depth", "1", f"file://{kalla}", str(klon)],
        check=True,
        capture_output=True,
    )
    resultat = kor("arkitekturmatt.py", klon)
    assert resultat.returncode == 1
    assert "grund klon" in resultat.stderr


@pytest.mark.parametrize("saknas", ["kontexter", "beroenden"])
def test_installningen_kontrolleras(tmp_path: Path, saknas: str) -> None:
    rot = _projekt(tmp_path)
    installning = las_json(rot, "config/grindar.json")
    del installning["arkitektur"][saknas]
    skriv_json(rot, "config/grindar.json", installning)
    resultat = kor("arkitekturmatt.py", rot)
    assert resultat.returncode == 1
    assert saknas in resultat.stderr
