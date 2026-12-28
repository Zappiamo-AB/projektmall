"""Inga villkor i jobbet *Arbetssättets verktyg* (beslut R1 punkt 5 och 6, issue #34).

Varken stegen eller jobbet får ha `continue-on-error` eller `if`, oavsett värde, så att ett fynd
inte kan döljas. Provet läser `ci.yml` utan att köra något.

Begränsning: provet körs i samma jobb. Om pytest-steget eller jobbet hoppas över, eller om
pytest-steget har `continue-on-error`, stoppar det därför inte ändringen i CI. Då fångas den bara
när proven körs på annat håll eller i granskningen.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from test_ruff import CI, ROT, _skriv_filer

FORBJUDNA_NYCKLAR = ("continue-on-error", "if")


# --- Läsa jobbet ------------------------------------------------------------------------------


def _verktygsjobbet(rot: Path) -> dict[str, Any]:
    """Jobbet `verktyg`, som ska finnas och ha steg. Annars skulle provet inte pröva något."""
    flodet: dict[str, Any] = yaml.safe_load((rot / CI).read_text(encoding="utf-8"))
    jobbet = flodet["jobs"].get("verktyg")
    assert jobbet, "ci.yml saknar jobbet verktyg"
    assert jobbet.get("steps"), "jobbet verktyg har inga steg"
    return jobbet


def _delarna(jobbet: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Jobbet och vart och ett av stegen, med ett namn som säger var i jobbet delen står."""
    stegen = {f"steg {nummer}": steg for nummer, steg in enumerate(jobbet["steps"], start=1)}
    return {"jobbet": jobbet} | stegen


def forbjudna_nycklarna(rot: Path = ROT) -> list[tuple[str, str]]:
    """De förbjudna nycklarna i jobbet, som par av delen och nyckeln."""
    return [
        (namnet, nyckel)
        for namnet, delen in _delarna(_verktygsjobbet(rot)).items()
        for nyckel in FORBJUDNA_NYCKLAR
        if nyckel in delen
    ]


# --- Det riktiga flödet -----------------------------------------------------------------------


def test_verktygsjobbet_och_dess_steg_har_varken_continue_on_error_eller_if() -> None:
    assert forbjudna_nycklarna() == []


# --- Motprov med påhittade flöden -------------------------------------------------------------

RENT_FLODE = """\
jobs:
  verktyg:
    runs-on: ubuntu-latest
    steps:
      - uses: exempel/checkout@v1
      - name: Prov
        run: prov
      - name: Lint
        run: lint
  annat:
    runs-on: ubuntu-latest
    steps:
      - name: Annat
        run: annat
"""
# Raden i det rena flödet som nyckeln skrivs efter, och nyckelns indrag.
PLATSERNA = {
    "jobbet": ("  verktyg:\n", 4),
    "steg 1": ("      - uses: exempel/checkout@v1\n", 8),
    "steg 2": ("      - name: Prov\n", 8),
    "steg 3": ("      - name: Lint\n", 8),
}
PLATSERNA_I_ETT_ANNAT_JOBB = {
    "jobbet": ("  annat:\n", 4),
    "steget": ("      - name: Annat\n", 8),
}
VARDENA = ("true", "false", "${{ always() }}")


def _skriv_flodet(rot: Path, plats: tuple[str, int], nyckelraden: str) -> None:
    """Det rena flödet med nyckelraden tillagd på platsen."""
    raden, indraget = plats
    _skriv_filer(rot, {CI: RENT_FLODE.replace(raden, f"{raden}{' ' * indraget}{nyckelraden}\n")})


def test_villkorsprovet_godtar_ett_rent_flode(tmp_path: Path) -> None:
    _skriv_filer(tmp_path, {CI: RENT_FLODE})
    assert forbjudna_nycklarna(tmp_path) == []


@pytest.mark.parametrize("varde", VARDENA)
@pytest.mark.parametrize("nyckel", FORBJUDNA_NYCKLAR)
@pytest.mark.parametrize("delen", PLATSERNA)
def test_villkorsprovet_faller_nyckeln_oavsett_varde(
    tmp_path: Path, delen: str, nyckel: str, varde: str
) -> None:
    _skriv_flodet(tmp_path, PLATSERNA[delen], f"{nyckel}: {varde}")
    assert forbjudna_nycklarna(tmp_path) == [(delen, nyckel)]


@pytest.mark.parametrize("nyckel", FORBJUDNA_NYCKLAR)
@pytest.mark.parametrize("delen", PLATSERNA_I_ETT_ANNAT_JOBB)
def test_villkorsprovet_godtar_nyckeln_i_ett_annat_jobb(
    tmp_path: Path, delen: str, nyckel: str
) -> None:
    _skriv_flodet(tmp_path, PLATSERNA_I_ETT_ANNAT_JOBB[delen], f"{nyckel}: true")
    assert forbjudna_nycklarna(tmp_path) == []


@pytest.mark.parametrize(
    ("flodet", "felet"),
    [
        ("jobs:\n  annat:\n    steps:\n      - run: annat\n", "saknar jobbet verktyg"),
        ("jobs:\n  verktyg:\n    runs-on: ubuntu-latest\n", "har inga steg"),
        ("jobs:\n  verktyg:\n    steps: []\n", "har inga steg"),
    ],
    ids=["utan-jobbet", "utan-steps", "tom-steps"],
)
def test_villkorsprovet_faller_ett_flode_utan_jobbet_eller_dess_steg(
    tmp_path: Path, flodet: str, felet: str
) -> None:
    _skriv_filer(tmp_path, {CI: flodet})
    with pytest.raises(AssertionError, match=felet):
        forbjudna_nycklarna(tmp_path)
