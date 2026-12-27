"""Golvet för arbetssättets skript och hookar (beslut R1, issue #12) står bara i
`.python-version` (beslut R1 punkt 4, issue #21).

Målet `pythonversion` i Makefile-exemplet i `docs/grindar.md` körs här med make i en temporär
katalog, med en egen `.python-version` och en falsk `python3` först i PATH. Den falska svarar
på `--version` och `-V` med sin version, och kör annars provets egen Python med en
`sitecustomize` som ger `sys.version_info` och `sys.version` den falska versionen. Versionerna
i de proven är påhittade och höga, så att de inte blir golvet i repot.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from pythonversionen import FILNAMN, skriv_versionen, version

ROT = Path(__file__).resolve().parents[2]
GRINDAR = ROT / "docs" / "grindar.md"
MAKE = shutil.which("make")

SITECUSTOMIZE = """import collections
import sys

_Version = collections.namedtuple("version_info", "major minor micro releaselevel serial")
sys.version_info = _Version({major}, {minor}, {micro}, "final", 0)
sys.version = "{text} (main, Jan  1 2026, 00:00:00) [Clang 17.0.0]"
sys.hexversion = ({major} << 24) | ({minor} << 16) | ({micro} << 8) | 0xF0
"""

FALSK_PYTHON = """#!/bin/sh
case "$1" in
--version | -V)
  echo "Python {text}"
  exit 0
  ;;
esac
PYTHONPATH="{site}" exec "{tolk}" "$@"
"""


# --- CI kör proven med golvet -----------------------------------------------------------------


def _verktygsjobbets_text() -> str:
    flodet: dict[str, Any] = yaml.safe_load(
        (ROT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    )
    stegen = flodet["jobs"]["verktyg"]["steps"]
    return "\n".join(str(steg.get("run", "")) for steg in stegen)


def test_ci_later_uv_lasa_versionen_ur_pythonversionsfilen() -> None:
    """uv läser `.python-version` också med `--no-project` (beslut R1 punkt 4)."""
    texten = _verktygsjobbets_text()
    assert "uv run" in texten
    assert "--python" not in texten, texten


# --- Målet pythonversion i Makefile-exemplet --------------------------------------------------


def _makefile_exemplet() -> str:
    """Det första make-blocket under rubriken om Makefile och CI."""
    texten = GRINDAR.read_text(encoding="utf-8")
    avsnittet = texten.split("## Makefile och CI", 1)[1]
    blocket = re.search(r"```make\n(.*?)```", avsnittet, re.DOTALL)
    assert blocket, "docs/grindar.md saknar Makefile-exemplet"
    return blocket.group(1)


def _forutsattningar(makefile: str, mal: str) -> list[str]:
    raden = re.search(rf"^{mal}:([^=\n]*)$", makefile, re.MULTILINE)
    assert raden, f"Makefile-exemplet saknar målet {mal}"
    return raden.group(1).split("##")[0].split()


@pytest.mark.parametrize("mal", ["install", "check"])
def test_install_och_check_kontrollerar_pythonversionen_forst(mal: str) -> None:
    assert _forutsattningar(_makefile_exemplet(), mal)[:1] == ["pythonversion"]


def _skriv_falsk_python(katalog: Path, version: str) -> Path:
    major, minor, micro = (int(del_) for del_ in version.split("."))
    site = katalog / "site"
    site.mkdir(parents=True)
    (site / "sitecustomize.py").write_text(
        SITECUSTOMIZE.format(major=major, minor=minor, micro=micro, text=version),
        encoding="utf-8",
    )
    bin_ = katalog / "bin"
    bin_.mkdir()
    falsk = bin_ / "python3"
    falsk.write_text(
        FALSK_PYTHON.format(text=version, site=site, tolk=sys.executable), encoding="utf-8"
    )
    falsk.chmod(0o755)
    return bin_


def _kor_pythonversion(
    katalog: Path, filens_version: str, version: str
) -> subprocess.CompletedProcess[str]:
    assert MAKE is not None
    bin_ = _skriv_falsk_python(katalog / "falsk", version)
    (katalog / "Makefile").write_text(_makefile_exemplet(), encoding="utf-8")
    skriv_versionen(katalog, filens_version)
    return subprocess.run(
        [MAKE, "pythonversion"],
        cwd=katalog,
        env={"PATH": f"{bin_}:/usr/bin:/bin", "HOME": str(katalog)},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@pytest.mark.skipif(MAKE is None, reason="make är inte installerat")
@pytest.mark.parametrize(
    ("filens_version", "version"), [("3.20", "3.19.9"), ("3.20", "3.9.6"), ("3.18", "3.17.2")]
)
def test_pythonversion_stannar_med_ett_fel_som_namner_filens_version_for_en_aldre_python(
    filens_version: str, version: str, tmp_path: Path
) -> None:
    """3.9 är äldre än 3.20, fast texten sorteras efter den."""
    resultat = _kor_pythonversion(tmp_path, filens_version, version)

    assert resultat.returncode != 0, resultat.stdout + resultat.stderr
    assert filens_version in resultat.stdout + resultat.stderr


@pytest.mark.skipif(MAKE is None, reason="make är inte installerat")
@pytest.mark.parametrize(
    ("filens_version", "version"), [("3.20", "3.20.0"), ("3.20", "3.21.1"), ("3.18", "3.19.0")]
)
def test_pythonversion_godkanner_filens_version_och_nyare(
    filens_version: str, version: str, tmp_path: Path
) -> None:
    resultat = _kor_pythonversion(tmp_path, filens_version, version)

    assert resultat.returncode == 0, resultat.stdout + resultat.stderr


# --- Inget kvar av macOS egen Python -----------------------------------------------------------

PYTHON_3_9 = re.compile(r"(?<![\d.])3\.9(?!\d)")


def _textfilerna() -> list[Path]:
    filerna = [*(ROT / "agent").rglob("*"), *(ROT / "scripts").rglob("*")]
    return [f for f in filerna if f.is_file() and "__pycache__" not in f.parts]


def _rader_som_namner_systemets_python(fil: Path) -> list[str]:
    rader = fil.read_text(encoding="utf-8").splitlines()
    return [
        f"{fil.relative_to(ROT)}:{nummer}: {rad.strip()}"
        for nummer, rad in enumerate(rader, start=1)
        if "/usr/bin/python3" in rad or PYTHON_3_9.search(rad)
    ]


def test_inget_skript_i_agent_eller_scripts_namner_usr_bin_python3_eller_python_3_9() -> None:
    fynd = [rad for fil in _textfilerna() for rad in _rader_som_namner_systemets_python(fil)]
    assert fynd == [], "\n".join(fynd)


# --- En källa för versionen (beslut R1 punkt 4, issue #21) -------------------------------------

FORMATET = re.compile(r"3\.\d\d\n?")


def test_pythonversionsfilen_finns_i_roten_med_formatet_3_nn() -> None:
    texten = (ROT / FILNAMN).read_text(encoding="utf-8")
    assert FORMATET.fullmatch(texten), repr(texten)


# Vaktprovet. Versionen får stå i `.python-version` och, som historik, i beslutet R1. Där står
# den i det som redan har beslutats och i underlaget, till exempel versionen som en runner har
# (med rättelsenumret efter) och sökvägar i Homebrew som nono prövades på. README.md får ha den
# på versionsraden, som beskriver vad varje version av mallen innehöll. Allt annat hänvisar till
# filen, så att ett byte bara ändrar den.
UNDANTAGNA_FILER = frozenset({FILNAMN, "specs/001-arbetssatt/research/R1-teknikstack.md"})
README_VERSIONSRAD = "Version "


def _monstret(version: str) -> re.Pattern[str]:
    """Versionen som text, i `sys.version_info` och i taggar som `py` följt av siffrorna.

    Ett längre versionsnummer som slutar på versionen (`1.7.42` för `7.42`) och ett annat
    tal (`13.12`, `3.120`) räknas inte.
    """
    huvud, del_ = version.split(".")
    return re.compile(
        rf"(?<![\d.]){huvud}\.{del_}(?!\d)"
        rf"|\(\s*{huvud}\s*,\s*{del_}\s*[,)]"
        rf"|\b(?:py|cp){huvud}{del_}\b"
    )


def _repots_filer() -> list[str]:
    """Filerna i git och de nya som inte är ignorerade, utom de undantagna."""
    kommando = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    utdata = subprocess.run(kommando, cwd=ROT, capture_output=True, text=True, check=True).stdout
    filerna = [fil for fil in utdata.split("\0") if fil]
    return [fil for fil in filerna if fil not in UNDANTAGNA_FILER and (ROT / fil).is_file()]


def _raderna(fil: str) -> list[str]:
    try:
        return (ROT / fil).read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        return []


def _ar_readmes_versionsrad(fil: str, rad: str) -> bool:
    return fil == "README.md" and rad.startswith(README_VERSIONSRAD)


def _hardkodade_i(fil: str, monstret: re.Pattern[str]) -> list[str]:
    return [
        f"{fil}:{nummer}: {rad.strip()}"
        for nummer, rad in enumerate(_raderna(fil), start=1)
        if monstret.search(rad) and not _ar_readmes_versionsrad(fil, rad)
    ]


def hardkodade(version: str) -> list[str]:
    """Raderna utanför undantagen som har versionen hårdkodad."""
    monstret = _monstret(version)
    return [rad for fil in _repots_filer() for rad in _hardkodade_i(fil, monstret)]


def test_versionen_star_inte_hardkodad_utanfor_pythonversionsfilen() -> None:
    fynd = hardkodade(version())
    assert fynd == [], "hänvisa till .python-version (R1) i stället:\n" + "\n".join(fynd)


@pytest.mark.parametrize(
    ("rad", "hardkodad"),
    [
        ("kräver Python 7.42 eller nyare", True),
        ('TOLKEN="/opt/homebrew/bin/python7.42"', True),
        ("brew install python@7.42", True),
        ("sys.version_info >= (7, 42) else", True),
        ('target-version = "py742"', True),
        ("Python 7.42.3 i runnern", True),
        ("verktyget 1.7.42", False),
        ("17.42 sekunder", False),
        ("versionen 7.420", False),
        ("Python 7.43 eller nyare", False),
    ],
)
def test_vaktprovet_kanner_igen_versionen_men_inte_andra_tal(rad: str, hardkodad: bool) -> None:
    """Med en påhittad version, så att tabellen inte själv blir ett fynd."""
    assert bool(_monstret("7.42").search(rad)) is hardkodad
