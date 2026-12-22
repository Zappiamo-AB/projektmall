"""Kravmatrisen och dess grind: scenarierna i specarna och testerna från adaptern (beslut R8)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import kravmatris_data
from grindprojekt import (
    adapter_som_misslyckas,
    adapter_som_skriver,
    installningen,
    kor,
    las_json,
    skriv,
    skriv_json,
)

SPECEN = """# Spec

### User Story 1 - Boka (Priority: P1)

**Acceptance Scenarios**:

1. **Given** en besökare, **When** hen bokar, **Then** kommer ett mejl (FR-001).
2. **Given** en bokning, **When** den avbokas, **Then** försvinner den.
   Det kontrolleras för hand.
3. **Given** en bokning, **When** den ändras, **Then** kommer ett nytt mejl.

---

## Requirements

- **FR-001** Systemet ska skicka ett mejl.
- **FR-002** Systemet ska logga.
"""


def _test(namn: str, *markningar: tuple[str, str], niva: str = "unit", **extra: Any) -> dict:
    return {
        "id": f"tests/{niva}/test_boka.py::{namn}",
        "niva": niva,
        "namn": namn,
        "markningar": [list(markning) for markning in markningar],
        **extra,
    }


def _projekt(rot: Path, tester: list[dict], fel: list[str] | None = None) -> Path:
    skriv(rot, "specs/001-boka/spec.md", SPECEN)
    kommando = adapter_som_skriver(rot, "tester", {"tester": tester, "fel": fel or []})
    installningen(
        rot,
        tackning={"nivaer": ["unit", "e2e"], "grindens_nivaer": ["unit"], "kallor": []},
        kravmatris={"tester": kommando},
    )
    return rot


def test_specen_ger_scenarierna_och_kraven(tmp_path: Path) -> None:
    skriv(tmp_path, "specs/001-boka/spec.md", SPECEN)
    [specen] = kravmatris_data.las_specarna(tmp_path)
    assert specen.nummer == "001"
    assert [s.id for s in specen.scenarier] == ["us1_s1", "us1_s2", "us1_s3"]
    assert [s.manuellt for s in specen.scenarier] == [False, True, False]
    assert specen.scenarier[0].krav == {"FR-001"}
    assert specen.krav == ["FR-001", "FR-002"]


def test_en_katalog_utan_nummer_ar_ingen_spec(tmp_path: Path) -> None:
    skriv(tmp_path, "specs/utkast/spec.md", SPECEN)
    assert kravmatris_data.las_specarna(tmp_path) == []


def test_matrisen_visar_tester_per_niva_bevis_och_luckor(tmp_path: Path) -> None:
    tester = [
        _test("test_us1_s1_mejl", ("001", "us1_s1")),
        _test("test_us1_s1_i_webblasaren", ("001", "us1_s1"), niva="e2e", bevis=["us1_s1"]),
    ]
    resultat = kor("kravmatris.py", _projekt(tmp_path, tester))
    assert resultat.returncode == 0, resultat.stderr
    assert "001 us1_s1  unit=1 e2e=1 bevis=ja" in resultat.stdout
    assert "001 us1_s2  manuellt" in resultat.stdout
    assert "001 us1_s3  lucka" in resultat.stdout
    assert "001 FR-001  scenarier: us1_s1" in resultat.stdout
    assert "001 FR-002  lucka" in resultat.stdout


def test_bevis_med_ett_id_som_inte_ar_en_strang_raknas_for_testets_scenarier(
    tmp_path: Path,
) -> None:
    tester = [_test("test_us1_s1", ("001", "us1_s1"), bevis_utan_strang=True)]
    resultat = kor("kravmatris.py", _projekt(tmp_path, tester))
    assert "001 us1_s1  unit=1 bevis=ja" in resultat.stdout


def test_avvikelserna_namnges(tmp_path: Path) -> None:
    tester = [
        _test("test_us9_s1_finns_inte", ("001", "us9_s1")),
        _test("test_us1_s3_fel_markning", ("001", "us1_s1")),
        _test("test_us1_s3_utan_markning"),
    ]
    resultat = kor("kravmatris.py", _projekt(tmp_path, tester))
    assert "Avvikelser (3):" in resultat.stdout
    assert "001:us9_s1 finns inte i specen" in resultat.stdout
    assert "id:t i namnet stämmer inte med märkningen 001:us1_s1" in resultat.stdout
    assert "us1_s3 i namnet, ingen märkning" in resultat.stdout


def test_specens_nummer_i_namnet_ska_stamma_med_markningen(tmp_path: Path) -> None:
    tester = [_test("test_002_us1_s1", ("001", "us1_s1"))]
    resultat = kor("kravmatris.py", _projekt(tmp_path, tester))
    assert "id:t i namnet stämmer inte med märkningen 001:us1_s1" in resultat.stdout


def test_baslinjen_far_dagens_luckor(tmp_path: Path) -> None:
    rot = _projekt(tmp_path, [_test("test_us1_s1", ("001", "us1_s1"))])
    resultat = kor("kravmatris.py", rot, "--skriv-baslinjen")
    assert resultat.returncode == 0, resultat.stderr
    assert las_json(rot, "config/kravmatris-baslinje.json") == {"luckor": ["001 us1_s3"]}


def _grinden(rot: Path, tester: list[dict], kanda: list[str]) -> tuple[int, str]:
    _projekt(rot, tester)
    skriv_json(rot, "config/kravmatris-baslinje.json", {"luckor": kanda})
    resultat = kor("kravmatrisgrind.py", rot)
    return resultat.returncode, resultat.stdout + resultat.stderr


def test_grinden_lyckas_med_kanda_luckor(tmp_path: Path) -> None:
    kod, text = _grinden(tmp_path, [_test("test_us1_s1", ("001", "us1_s1"))], ["001 us1_s3"])
    assert kod == 0
    assert "inga avvikelser och inga nya luckor (1 kända luckor)" in text


def test_grinden_fallerar_vid_en_ny_lucka(tmp_path: Path) -> None:
    kod, text = _grinden(tmp_path, [_test("test_us1_s1", ("001", "us1_s1"))], [])
    assert kod == 1
    assert "Försämring: 001 us1_s3 saknar ett märkt test" in text


def test_grinden_fallerar_vid_en_avvikelse(tmp_path: Path) -> None:
    tester = [_test("test_us1_s1", ("001", "us1_s1")), _test("test_x", ("001", "us7_s1"))]
    kod, text = _grinden(tmp_path, tester, ["001 us1_s3"])
    assert kod == 1
    assert "Försämring: avvikelse i" in text and "001:us7_s1 finns inte i specen" in text


def test_grinden_sager_nar_en_kand_lucka_ar_stangd(tmp_path: Path) -> None:
    tester = [_test("test_us1_s1", ("001", "us1_s1")), _test("test_us1_s3", ("001", "us1_s3"))]
    kod, text = _grinden(tmp_path, tester, ["001 us1_s3"])
    assert kod == 0
    assert "Bättre: luckan 001 us1_s3 är stängd." in text
    assert "make kravmatrisbaslinje" in text


def test_grinden_sager_nar_en_kand_lucka_har_forsvunnit_ur_specen(tmp_path: Path) -> None:
    kod, text = _grinden(
        tmp_path, [_test("test_us1_s1", ("001", "us1_s1"))], ["001 us1_s3", "001 us4_s1"]
    )
    assert kod == 0
    assert "Bättre: scenariot 001 us4_s1 har försvunnit ur specen" in text


def test_grinden_sager_nar_en_kand_lucka_kontrolleras_for_hand(tmp_path: Path) -> None:
    kod, text = _grinden(
        tmp_path, [_test("test_us1_s1", ("001", "us1_s1"))], ["001 us1_s2", "001 us1_s3"]
    )
    assert kod == 0
    assert "Bättre: scenariot 001 us1_s2 kontrolleras för hand" in text


def test_grinden_fallerar_nar_adaptern_inte_kunde_lasa_alla_tester(tmp_path: Path) -> None:
    _projekt(tmp_path, [], fel=["tests/unit/test_trasig.py"])
    skriv_json(tmp_path, "config/kravmatris-baslinje.json", {"luckor": []})
    resultat = kor("kravmatrisgrind.py", tmp_path)
    assert resultat.returncode == 1
    assert "tests/unit/test_trasig.py" in resultat.stderr


def test_grinden_fallerar_utan_baslinje(tmp_path: Path) -> None:
    _projekt(tmp_path, [])
    resultat = kor("kravmatrisgrind.py", tmp_path)
    assert resultat.returncode == 1
    assert "make kravmatrisbaslinje" in resultat.stderr


def test_en_adapter_som_misslyckas_ger_ett_tydligt_fel(tmp_path: Path) -> None:
    skriv(tmp_path, "specs/001-boka/spec.md", SPECEN)
    installningen(tmp_path, kravmatris={"tester": adapter_som_misslyckas(tmp_path, "tester")})
    resultat = kor("kravmatris.py", tmp_path)
    assert resultat.returncode == 1
    assert "adaptern" in resultat.stderr and "gick sönder" in resultat.stderr


@pytest.mark.parametrize(
    "data",
    [
        {"fel": []},
        {"tester": [{"namn": "test_x"}], "fel": []},
        {"tester": [_test("test_x", ("001",))], "fel": []},
    ],
)
def test_adapterns_data_kontrolleras(tmp_path: Path, data: dict) -> None:
    skriv(tmp_path, "specs/001-boka/spec.md", SPECEN)
    installningen(tmp_path, kravmatris={"tester": adapter_som_skriver(tmp_path, "tester", data)})
    resultat = kor("kravmatris.py", tmp_path)
    assert resultat.returncode == 1
    assert "tester" in resultat.stderr
