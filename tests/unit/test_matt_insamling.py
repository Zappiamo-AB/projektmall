"""Måtten i varje PR, räknade ur täckningen, kravmatrisen och arkitekturen (beslut R8)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from grindprojekt import adapter_som_skriver, installningen, kor, skriv, skriv_json

SPECEN = """### User Story 1 - Boka (Priority: P1)

**Acceptance Scenarios**:

1. **Given** en besökare, **When** hen bokar, **Then** kommer ett mejl.
2. **Given** en bokning, **When** den ändras, **Then** kommer ett nytt mejl.
3. **Given** en bokning, **When** den avbokas, **Then** försvinner den.
"""

TESTERNA = {
    "tester": [
        {"id": "a", "niva": "unit", "namn": "test_us1_s1", "markningar": [["001", "us1_s1"]]},
        {"id": "b", "niva": "unit", "namn": "test_us9_s1", "markningar": [["001", "us9_s1"]]},
    ],
    "fel": [],
}

BEROENDEN = {"beroenden": {"a": ["b"], "b": ["a"], "c": ["a", "b"]}}

TACKNING = {"nivaer": ["unit", "e2e"], "grindens_nivaer": ["unit"], "kallor": []}


def _git(rot: Path, *argument: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=Prov", "-c", "user.email=prov@example.com", *argument],
        cwd=rot,
        check=True,
        capture_output=True,
    )


def _projekt(rot: Path, testerna: dict[str, Any] = TESTERNA, **avsnitt: Any) -> Path:
    skriv(rot, "specs/001-boka/spec.md", SPECEN)
    standard = {
        "tackning": TACKNING,
        "kravmatris": {"tester": adapter_som_skriver(rot, "tester", testerna)},
        "arkitektur": {
            "kontexter": "src",
            "beroenden": adapter_som_skriver(rot, "beroenden", BEROENDEN),
        },
    }
    installningen(rot, **{**standard, **avsnitt})
    _git(rot, "init", "-q")
    _git(rot, "add", ".")
    _git(rot, "commit", "-q", "-m", "start")
    return rot


def _lcov(rot: Path, niva: str, korda: int, alla: int) -> None:
    rader = [f"DA:{rad},{1 if rad <= korda else 0}" for rad in range(1, alla + 1)]
    skriv(rot, f".tackning/{niva}.lcov", "\n".join(["SF:x.go", *rader, "end_of_record", ""]))


def _matten(rot: Path, *argument: str) -> dict[str, Any]:
    resultat = kor("matt_insamling.py", rot, *argument)
    assert resultat.returncode == 0, resultat.stderr
    matten: dict[str, Any] = json.loads(resultat.stdout)
    return matten


def test_alla_matt_raknas(tmp_path: Path) -> None:
    rot = _projekt(tmp_path)
    _lcov(rot, "unit", 3, 4)
    _lcov(rot, "e2e", 4, 4)
    assert _matten(rot) == {
        "tackning": 75.0,
        "tackning_alla": 100.0,
        "scenarier_med_test": 1,
        "luckor": 2,
        "avvikelser": 1,
        "cykler": 1,
        "beroenden": 4,
        "par": 0,
        "dubbletter": 0,
    }


def test_grindens_tackning_saknas_nar_en_niva_saknar_data(tmp_path: Path) -> None:
    rot = _projekt(tmp_path)
    _lcov(rot, "e2e", 1, 2)
    matten = _matten(rot)
    assert matten["tackning"] is None
    assert matten["tackning_alla"] == 50.0


def test_utan_tackningsdata_saknas_bada_tackningsmatten(tmp_path: Path) -> None:
    matten = _matten(_projekt(tmp_path))
    assert matten["tackning"] is None
    assert matten["tackning_alla"] is None


def test_kravmatrisens_matt_saknas_nar_adaptern_inte_kunde_lasa_alla_tester(
    tmp_path: Path,
) -> None:
    rot = _projekt(tmp_path, testerna={**TESTERNA, "fel": ["tests/unit/test_trasig.py"]})
    matten = _matten(rot)
    assert matten["scenarier_med_test"] is None
    assert matten["luckor"] is None
    assert matten["avvikelser"] is None


def test_en_grind_utan_avsnitt_ger_matt_som_saknas(tmp_path: Path) -> None:
    rot = tmp_path
    skriv(rot, "specs/001-boka/spec.md", SPECEN)
    installningen(rot, tackning=TACKNING)
    _lcov(rot, "unit", 1, 1)
    matten = _matten(rot)
    assert matten["tackning"] == 100.0
    assert matten["luckor"] is None
    assert matten["cykler"] is None
    assert matten["dubbletter"] is None


def test_tomma_lcov_filer_ger_tackning_som_saknas(tmp_path: Path) -> None:
    rot = _projekt(tmp_path)
    skriv(rot, ".tackning/unit.lcov", "")
    skriv(rot, ".tackning/e2e.lcov", "")
    matten = _matten(rot)
    assert matten["tackning"] is None
    assert matten["tackning_alla"] is None


# --- Måtten från den gröna körningen (--fran, beslut R8 punkt 8) --------------------------

GRONA_MATT = {
    "tackning": 81.5,
    "tackning_alla": 90.0,
    "scenarier_med_test": 7,
    "luckor": 8,
    "avvikelser": 9,
    "cykler": 5,
    "beroenden": 6,
    "par": 2,
    "dubbletter": 3,
}
KRAVMATRISENS_MATT = {"scenarier_med_test": 1, "luckor": 2, "avvikelser": 1}


def _matten_fran(rot: Path, grona: dict[str, Any]) -> dict[str, Any]:
    return _matten(rot, "--fran", str(skriv_json(rot, "matt-gron/matt.json", grona)))


def test_med_fran_raknas_bara_kravmatrisens_matt_om(tmp_path: Path) -> None:
    rot = _projekt(tmp_path)
    _lcov(rot, "unit", 3, 4)
    _lcov(rot, "e2e", 4, 4)
    assert _matten_fran(rot, GRONA_MATT) == {**GRONA_MATT, **KRAVMATRISENS_MATT}


def test_ett_matt_som_saknas_i_filen_blir_null(tmp_path: Path) -> None:
    rot = _projekt(tmp_path)
    _lcov(rot, "unit", 3, 4)
    _lcov(rot, "e2e", 4, 4)
    grona = {"tackning_alla": 90.0, "cykler": 5}
    vantat = {**dict.fromkeys(GRONA_MATT), **grona, **KRAVMATRISENS_MATT}
    assert _matten_fran(rot, grona) == vantat


@pytest.mark.parametrize("innehallet", [None, "", "{trasig"], ids=["saknas", "tom", "trasig"])
def test_en_fil_som_inte_gar_att_lasa_faller_insamlingen(
    tmp_path: Path, innehallet: str | None
) -> None:
    rot = _projekt(tmp_path)
    _matten_fran(rot, GRONA_MATT)  # samma kommando med en fil som går att läsa
    filen = rot / "matt-gron" / "matt.json"
    filen.unlink()
    if innehallet is not None:
        filen.write_text(innehallet, encoding="utf-8")
    resultat = kor("matt_insamling.py", rot, "--fran", str(filen))
    assert resultat.returncode != 0
    assert resultat.stdout == ""
