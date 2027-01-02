"""Proven körs parallellt med `pytest-xdist` (beslut R1 punkt 8, issue #63).

Versionen och antalet arbetare är fasta och står på två ställen som provet håller lika: steget i
jobbet *Arbetssättets verktyg* och Makefile-exemplet i `docs/grindar.md`. CI-stegets rad läses
utan att köras. Exemplets `make check` körs med påhittade program (`test_check_dok.py`), så att
variablerna i det är utbytta.
"""

from __future__ import annotations

import shlex
from itertools import pairwise
from pathlib import Path

import pytest
from test_check_dok import kor_makefilen, makefile_exemplet, provkommandona
from test_ruff import CI, GRINDAR, ROT, _skriv_filer, _verktygsjobbets_kommandon

CI_STEGET = "steget i Arbetssättets verktyg"
EXEMPLET = "Makefile-exemplet i docs/grindar.md"
PROVEN = "tests/unit"
XDIST = "pytest-xdist"

# Kravet på pytest-xdist och antalet arbetare på en kommandorad.
Installningen = tuple[list[str], list[str]]
BESLUTET: Installningen = (["pytest-xdist==3.9.0"], ["4"])


# --- Läsa ställena ---------------------------------------------------------------------------


def _vardena(argument: list[str], flaggan: str) -> list[str]:
    """Värdet efter varje förekomst av flaggan."""
    return [varde for namn, varde in pairwise(argument) if namn == flaggan]


def _installningen(argument: list[str]) -> Installningen:
    kraven = [krav for krav in _vardena(argument, "--with") if krav.startswith(XDIST)]
    return kraven, _vardena(argument, "-n")


def _kor_proven(argument: list[str]) -> bool:
    return "pytest" in argument and PROVEN in argument


def _i_ci(rot: Path) -> list[Installningen]:
    stegen = [shlex.split(text, comments=True) for text in _verktygsjobbets_kommandon(rot)]
    return [_installningen(orden) for orden in stegen if _kor_proven(orden)]


def _i_exemplet(rot: Path, katalog: Path, *variabler: str) -> list[Installningen]:
    anropen = kor_makefilen(katalog, makefile_exemplet(rot), "check", *variabler)
    argumenten = [list(anropet.argument) for anropet in provkommandona(anropen)]
    return [_installningen(argument) for argument in argumenten if _kor_proven(argument)]


def installningarna(rot: Path, katalog: Path) -> dict[str, list[Installningen]]:
    """Inställningen för varje körning av `tests/unit` på vart och ett av ställena."""
    return {CI_STEGET: _i_ci(rot), EXEMPLET: _i_exemplet(rot, katalog)}


def foljer_beslutet(stallena: dict[str, list[Installningen]]) -> bool:
    """Varje ställe kör proven, och alltid med beslutets version och antal arbetare."""
    alla = [installningen for stallet in stallena.values() for installningen in stallet]
    return all(stallena.values()) and all(installningen == BESLUTET for installningen in alla)


# --- Versionen och antalet är desamma --------------------------------------------------------


def test_ci_och_makefile_exemplet_kor_proven_med_beslutets_version_och_arbetare(
    tmp_path: Path,
) -> None:
    stallena = installningarna(ROT, tmp_path)
    assert foljer_beslutet(stallena), stallena


@pytest.mark.parametrize("arbetare", ["0", "2"])
def test_arbetare_andrar_antalet_i_makefile_exemplet(tmp_path: Path, arbetare: str) -> None:
    installningar = _i_exemplet(ROT, tmp_path, f"ARBETARE={arbetare}")
    assert [antalet for _, antalet in installningar] == [[arbetare]], installningar


# --- Provet fäller en avvikelse --------------------------------------------------------------


def _raden(krav: str = "--with pytest-xdist==3.9.0 ", arbetare: str = "-n 4 ") -> str:
    return f"uv run --no-project --with pytest==8.4.2 {krav}python -m pytest {arbetare}{PROVEN}"


def _skriv_stallena(rot: Path, ci: str, exemplet: str, jobbet: str = "verktyg") -> None:
    filerna = {
        CI: f"jobs:\n  {jobbet}:\n    steps:\n      - run: |\n          {ci}\n",
        GRINDAR: f"## Makefile och CI\n\n```make\ncheck:\n\t{exemplet}\n```\n",
    }
    _skriv_filer(rot, filerna)


AVVIKELSERNA = {
    "annan-version": _raden(krav="--with pytest-xdist==3.8.0 "),
    "inte-exakt-version": _raden(krav="--with 'pytest-xdist>=3.9.0' "),
    "utan-version": _raden(krav="--with pytest-xdist "),
    "utan-xdist": _raden(krav=""),
    "annat-antal": _raden(arbetare="-n 5 "),
    "alla-karnor": _raden(arbetare="-n auto "),
    "utan-antal": _raden(arbetare=""),
    "antalet-tva-ganger": _raden(arbetare="-n 4 -n 5 "),
    "utan-prov": "true",
}


def test_provet_godtar_beslutets_rad_pa_bada_stallena(tmp_path: Path) -> None:
    _skriv_stallena(tmp_path, _raden(), _raden())
    assert foljer_beslutet(installningarna(tmp_path, tmp_path / "make"))


@pytest.mark.parametrize("avvikelsen", AVVIKELSERNA.values(), ids=AVVIKELSERNA.keys())
@pytest.mark.parametrize("stallet", [CI_STEGET, EXEMPLET], ids=["ci", "makefile"])
def test_provet_faller_en_avvikelse_pa_ett_av_stallena(
    tmp_path: Path, stallet: str, avvikelsen: str
) -> None:
    """Med avvikelsen på det ena stället och beslutets rad på det andra."""
    raderna = {CI_STEGET: _raden(), EXEMPLET: _raden()} | {stallet: avvikelsen}
    _skriv_stallena(tmp_path, raderna[CI_STEGET], raderna[EXEMPLET])
    assert not foljer_beslutet(installningarna(tmp_path, tmp_path / "make"))


def test_provet_faller_ett_steg_i_ett_annat_jobb(tmp_path: Path) -> None:
    _skriv_stallena(tmp_path, _raden(), _raden(), jobbet="annat")
    assert not foljer_beslutet(installningarna(tmp_path, tmp_path / "make"))
