"""Python 3.12 eller nyare för arbetssättets skript och hookar (beslut R1, issue #12).

Målet `pythonversion` i Makefile-exemplet i `docs/grindar.md` körs här med make i en temporär
katalog, med en falsk `python3` först i PATH. Den falska svarar på `--version` och `-V` med sin
version, och kör annars provets egen Python med en `sitecustomize` som ger `sys.version_info`
och `sys.version` den falska versionen.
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


def test_ci_kor_arbetssattets_prov_med_python_3_12() -> None:
    texten = _verktygsjobbets_text()
    assert "uv run" in texten
    assert "--python 3.12" in texten, texten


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


def _kor_pythonversion(katalog: Path, version: str) -> subprocess.CompletedProcess[str]:
    assert MAKE is not None
    bin_ = _skriv_falsk_python(katalog / "falsk", version)
    (katalog / "Makefile").write_text(_makefile_exemplet(), encoding="utf-8")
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
@pytest.mark.parametrize("version", ["3.11.9", "3.9.6"])
def test_pythonversion_stannar_med_ett_fel_som_namner_3_12_for_en_aldre_python(
    version: str, tmp_path: Path
) -> None:
    resultat = _kor_pythonversion(tmp_path, version)

    assert resultat.returncode != 0, resultat.stdout + resultat.stderr
    assert "3.12" in resultat.stdout + resultat.stderr


@pytest.mark.skipif(MAKE is None, reason="make är inte installerat")
@pytest.mark.parametrize("version", ["3.12.0", "3.14.2"])
def test_pythonversion_godkanner_python_3_12_och_nyare(version: str, tmp_path: Path) -> None:
    resultat = _kor_pythonversion(tmp_path, version)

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
