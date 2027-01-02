"""Målet `check-dok` och tidsgränsen i Makefile-exemplet (beslut R8 punkt 9 och 10, issue #63).

Proven skriver exemplet i `docs/grindar.md` till en tillfällig katalog och kör det där med
påhittade `uv` och `python3` först i PATH. De kör inga prov och inga grindar, utan skriver sina
argument i en logg. Det påhittade `python3` startar kommandot efter `scripts/tidsgrans.py`, så att
loggen visar vilka kommandon som har en tidsgräns oavsett hur raden är skriven.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest
from grindprojekt import skriv
from test_ruff import GRINDAR, ROT

MALETS_GRANS = 60  # sekunder. Målen kör bara de påhittade programmen.

FALSKT_UV = """#!/bin/sh
{ printf 'uv\\t%s' "$PROVETS_TIDSGRANS"; printf '\\t%s' "$@"; echo; } >>"$PROVETS_LOGG"
"""
FALSKT_PYTHON = """#!/bin/sh
{ printf 'python3\\t%s' "$PROVETS_TIDSGRANS"; printf '\\t%s' "$1"; echo; } >>"$PROVETS_LOGG"
[ "$1" = scripts/tidsgrans.py ] || exit 0
[ "$3" = -- ] || exit 2
export PROVETS_TIDSGRANS="$2"
shift 3
exec "$@"
"""
# Det som ett yttre `make` lämnar i miljön till proven det kör.
FRAN_ETT_YTTRE_MAKE = {"MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES"}
VARIABLERNA = {"ARBETARE", "TIDSGRANS"}

MALEN = re.compile(r"^([a-z][\w-]*):(?!=)", re.MULTILINE)

UNIKA_ID = {
    "tests/unit/test_uppgifter.py::test_uppgifts_id_ar_unika_i_alla_specar",
    "tests/unit/test_researchnummer.py::test_researchnummer_ar_unika_i_alla_specar",
}
GRINDARNA = {
    "scripts/arkitekturgrind.py",
    "scripts/kravmatrisgrind.py",
    "scripts/tackningsgrind.py",
}


# --- Köra exemplet ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Anrop:
    """Ett anrop av ett påhittat program. `gransen` är tom utan `scripts/tidsgrans.py`."""

    programmet: str
    gransen: str
    argument: tuple[str, ...]

    def ar_ett_testkommando(self) -> bool:
        return self.programmet == "uv" and "pytest" in self.argument


def makefile_exemplet(rot: Path = ROT) -> str:
    """Det första make-blocket under rubriken om Makefile och CI."""
    avsnittet = (rot / GRINDAR).read_text(encoding="utf-8").split("## Makefile och CI", 1)[-1]
    blocket = re.search(r"```make\n(.*?)```", avsnittet, re.DOTALL)
    assert blocket, "docs/grindar.md saknar Makefile-exemplet"
    return blocket.group(1)


def _miljon(katalog: Path) -> dict[str, str]:
    bort = FRAN_ETT_YTTRE_MAKE | VARIABLERNA
    arvda = {namn: varde for namn, varde in os.environ.items() if namn not in bort}
    return arvda | {
        "PATH": f"{katalog / 'bin'}:{os.environ['PATH']}",
        "PROVETS_LOGG": str(katalog / "logg"),
        "PROVETS_TIDSGRANS": "",
    }


def _anropet(raden: str) -> Anrop:
    programmet, gransen, *argument = raden.split("\t")
    return Anrop(programmet, gransen, tuple(argument))


def kor_makefilen(katalog: Path, makefilen: str, *argument: str) -> list[Anrop]:
    """Kör `make` med argumenten i katalogen och svarar med anropen av `uv` och `python3`."""
    skriv(katalog, "Makefile", makefilen)
    skriv(katalog, ".python-version", "3.12\n")
    skriv(katalog, "bin/uv", FALSKT_UV).chmod(0o755)
    skriv(katalog, "bin/python3", FALSKT_PYTHON).chmod(0o755)
    loggen = skriv(katalog, "logg", "")
    svar = subprocess.run(
        ["make", *argument],
        cwd=katalog,
        env=_miljon(katalog),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
        timeout=MALETS_GRANS,
    )
    assert svar.returncode == 0, svar.stdout + svar.stderr
    return [_anropet(raden) for raden in loggen.read_text(encoding="utf-8").splitlines()]


def provkommandona(anropen: list[Anrop]) -> list[Anrop]:
    return [anropet for anropet in anropen if anropet.ar_ett_testkommando()]


# --- check-dok -------------------------------------------------------------------------------


def _kor_check_dok(katalog: Path) -> list[Anrop]:
    """Anropen av `make check-dok` i exemplet."""
    exemplet = makefile_exemplet()
    assert "check-dok" in MALEN.findall(exemplet), "Makefile-exemplet saknar målet check-dok"
    return kor_makefilen(katalog, exemplet, "check-dok")


def _utan_provkommandona(anropen: list[Anrop]) -> list[Anrop]:
    return [a for a in anropen if a.programmet == "uv" and not a.ar_ett_testkommando()]


def test_check_dok_kor_malet_lint(tmp_path: Path) -> None:
    check_dok = _kor_check_dok(tmp_path / "check-dok")
    lint = kor_makefilen(tmp_path / "lint", makefile_exemplet(), "lint")
    assert lint, "målet lint kör inget med uv"
    assert _utan_provkommandona(check_dok) == lint


def test_check_dok_kor_kravmatrisgrinden_och_ingen_annan_grind(tmp_path: Path) -> None:
    skripten = {a.argument[0] for a in _kor_check_dok(tmp_path) if a.programmet == "python3"}
    assert skripten & GRINDARNA == {"scripts/kravmatrisgrind.py"}


def _proven(anropen: list[Anrop]) -> list[str]:
    """Testfilerna, katalogerna och proven som provkommandona får som argument."""
    return [
        argumentet
        for anropet in provkommandona(anropen)
        for argumentet in anropet.argument
        if argumentet.startswith("tests")
    ]


def test_check_dok_kor_bara_proven_att_id_och_beslutsnummer_ar_unika(tmp_path: Path) -> None:
    assert sorted(_proven(_kor_check_dok(tmp_path))) == sorted(UNIKA_ID)


@pytest.mark.parametrize("provet", sorted(UNIKA_ID))
def test_proven_som_check_dok_kor_finns(provet: str) -> None:
    """Byter ett prov namn ska det bytas i exemplet och här."""
    filen, namnet = provet.split("::")
    assert f"\ndef {namnet}(" in (ROT / filen).read_text(encoding="utf-8")


# --- Varje testkommando har en tidsgräns -----------------------------------------------------


def _utan_tidsgrans(anropen: list[Anrop]) -> list[Anrop]:
    return [anropet for anropet in provkommandona(anropen) if not anropet.gransen]


def test_varje_testkommando_i_exemplet_har_en_tidsgrans(tmp_path: Path) -> None:
    """Alla mål i exemplet körs, så att ett nytt mål med ett testkommando också provas."""
    exemplet = makefile_exemplet()
    anropen = kor_makefilen(tmp_path, exemplet, *MALEN.findall(exemplet))
    assert provkommandona(anropen), "exemplet kör inga prov"
    assert _utan_tidsgrans(anropen) == []


MED_GRANS = "python3 scripts/tidsgrans.py 5 --"


@pytest.mark.parametrize(
    ("receptet", "antal_utan"),
    [
        (f"{MED_GRANS} uv run pytest tests/unit", 0),
        (f"A=b {MED_GRANS} uv run python -m pytest tests/unit && uv run coverage lcov", 0),
        (f"{MED_GRANS} sh -c 'uv run pytest tests/a && uv run pytest tests/b'", 0),
        ("uv run pytest tests/unit", 1),
        (f"{MED_GRANS} uv run pytest tests/a && uv run pytest tests/b", 1),
        (f"{MED_GRANS} true; uv run pytest tests/unit", 1),
        ("echo scripts/tidsgrans.py 5 -- ; uv run pytest tests/unit", 1),
    ],
    ids=[
        "med-grans",
        "med-variabel-fore",
        "flera-i-ett-skal",
        "utan-grans",
        "bara-det-forsta",
        "gransen-pa-ett-annat-kommando",
        "skriptet-bara-namnt",
    ],
)
def test_gransprovet_faller_ett_testkommando_utan_tidsgrans(
    tmp_path: Path, receptet: str, antal_utan: int
) -> None:
    """Med påhittade recept i en tillfällig Makefile."""
    anropen = kor_makefilen(tmp_path, f"test:\n\t{receptet}\n", "test")
    assert provkommandona(anropen)
    assert len(_utan_tidsgrans(anropen)) == antal_utan
