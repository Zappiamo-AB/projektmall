"""Golvet för arbetssättets skript och hookar (beslut R1, issue #12) står bara i
`.python-version` (beslut R1 punkt 4, issue #21).

Målet `pythonversion` i Makefile-exemplet i `docs/grindar.md` körs här med make i en temporär
katalog, med en egen `.python-version` och en falsk `python3` först i PATH. Den falska svarar
på `--version` och `-V` med sin version, och kör annars provets egen Python med en
`sitecustomize` som ger `sys.version_info` och `sys.version` den falska versionen. Versionerna
i de proven är påhittade och höga, så att de inte blir golvet i repot.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml
from pythonversionen import (
    FELAKTIGA,
    FILNAMN,
    GILTIGA_FORMAT,
    GILTIGA_RATTELSEDELAR,
    felaktigt_innehall,
    filens_byte,
    med_rattelse,
    skriv_versionen,
    version,
)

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
    katalog: Path, filens_version: str | None, version: str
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


@pytest.mark.skipif(MAKE is None, reason="make är inte installerat")
def test_pythonversion_namner_bara_3_nn_nar_filen_har_en_rattelsedel(tmp_path: Path) -> None:
    """Förgranskningen av PR #22: felet säger golvet `3.NN`, inte filens rättelsedel."""
    resultat = _kor_pythonversion(tmp_path, "3.20.5", "3.19.9")

    utdata = resultat.stdout + resultat.stderr
    assert resultat.returncode != 0, utdata
    assert "3.20" in utdata
    assert "3.20.5" not in utdata


@pytest.mark.skipif(MAKE is None, reason="make är inte installerat")
def test_pythonversion_stannar_med_ett_eget_fel_som_namner_filen_nar_den_saknas(
    tmp_path: Path,
) -> None:
    """Förgranskningen av PR #22: ett begripligt fel i stället för en Traceback."""
    resultat = _kor_pythonversion(tmp_path, None, "3.20.0")

    utdata = resultat.stdout + resultat.stderr
    assert resultat.returncode != 0, utdata
    assert FILNAMN in utdata
    assert "Traceback" not in utdata


# --- CI kör proven med versionen i filen (beslut R1 punkt 4) ----------------------------------


@pytest.mark.skipif(
    os.environ.get("GITHUB_ACTIONS") != "true",
    reason="bara i GitHub Actions, där uv ska läsa .python-version (R1 punkt 4)",
)
def test_i_github_actions_har_tolken_versionen_i_pythonversionsfilen() -> None:
    """Visar att uv i CI-jobbet *Arbetssättets verktyg* läser filen."""
    assert f"{sys.version_info[0]}.{sys.version_info[1]}" == version(), sys.version


# --- Tolken i Projektets kontroller och Måtten i PR:en (beslut R1 punkt 4, issue #20) ---------
# Jobben kör `python3` direkt, så de installerar tolken med setup-python och
# `python-version-file: .python-version` direkt efter utcheckningen. Ett steg i båda jobben
# fäller jobbet om `python3` inte har `3.NN` ur filen. Projektets kontroller installerar också uv
# med samma fästa setup-uv och samma version som Arbetssättets verktyg.

CI = ROT / ".github" / "workflows" / "ci.yml"
BASH = shutil.which("bash")
JOBBEN_MED_SETUP_PYTHON = ("projekt", "matt")
# Namnet på steget som fäller jobbet när `python3` inte har `3.NN` ur `.python-version`.
VERSIONSSTEGET = "Pythonversionen stämmer med .python-version"
SETUP_PYTHON = "actions/setup-python"
SETUP_UV = "astral-sh/setup-uv"
UTCHECKNINGEN = "actions/checkout"
FAST_SHA = re.compile(r"@[0-9a-f]{40}$")
KOR_PYTHON3_ELLER_MAKE = re.compile(r"\b(?:python3|make)\b")

Steg = dict[str, Any]


def _ci_text() -> str:
    return CI.read_text(encoding="utf-8")


def _stegen(text: str, jobb: str) -> list[Steg]:
    flodet: dict[str, Any] = yaml.safe_load(text)
    stegen: list[Steg] = flodet["jobs"].get(jobb, {}).get("steps", [])
    return stegen


def _ar_action(steg: Steg, action: str) -> bool:
    return str(steg.get("uses", "")).startswith(f"{action}@")


def _ar_versionssteget(steg: Steg) -> bool:
    return steg.get("name") == VERSIONSSTEGET


def _kor_python3_eller_make(steg: Steg) -> bool:
    return bool(KOR_PYTHON3_ELLER_MAKE.search(str(steg.get("run", ""))))


def _kor_python3_eller_make_utom_versionssteget(steg: Steg) -> bool:
    return not _ar_versionssteget(steg) and _kor_python3_eller_make(steg)


def _forsta(stegen: list[Steg], villkor: Any) -> int | None:
    return next((i for i, steg in enumerate(stegen) if villkor(steg)), None)


def _stegets_plats(stegen: list[Steg], villkor: Any, fore: Any, vad: str) -> list[str]:
    """Felet när steget saknas eller står efter första steget som uppfyller `fore`."""
    plats = _forsta(stegen, villkor)
    if plats is None:
        return [f"{vad} saknas"]
    forsta = _forsta(stegen, fore)
    if forsta is not None and forsta < plats:
        return [f"{vad} står efter första steget som kör python3 eller make"]
    return []


def _utcheckningen_kommer_forst(stegen: list[Steg]) -> bool:
    """Utcheckningen står före setup-python, som provet redan vet finns."""
    utcheckningen = _forsta(stegen, lambda s: _ar_action(s, UTCHECKNINGEN))
    plats = _forsta(stegen, lambda s: _ar_action(s, SETUP_PYTHON))
    return utcheckningen is not None and utcheckningen < (plats or 0)


def _efter_utcheckningen(stegen: list[Steg], vad: str) -> list[str]:
    if not _utcheckningen_kommer_forst(stegen):
        return [f"{vad} står inte efter utcheckningen"]
    return []


def _fast_med_sha(steg: Steg, vad: str) -> list[str]:
    if not FAST_SHA.search(str(steg.get("uses", ""))):
        return [f"{vad} är inte fäst med en SHA på 40 tecken"]
    return []


def _taggen_i_en_kommentar(text: str, action: str) -> list[str]:
    raderna = re.findall(rf"uses:\s*{re.escape(action)}@.*", text)
    med_taggen = re.compile(rf"uses:\s*{re.escape(action)}@[0-9a-f]{{40}} # v\S+")
    return [
        f"{rad.strip()} saknar taggen i en kommentar"
        for rad in raderna
        if not med_taggen.match(rad)
    ]


def _las_versionsfilen(steg: Steg, vad: str) -> list[str]:
    with_ = _with(steg)
    if with_.get("python-version-file") != FILNAMN or "python-version" in with_:
        return [f"{vad} läser inte versionen ur {FILNAMN}: {with_}"]
    return []


def fel_i_setup_python(text: str, jobb: str) -> list[str]:
    """Felen i jobbets setup-python: plats, fästning, kommentar och versionsfilen."""
    stegen = _stegen(text, jobb)
    vad = f"{jobb}: {SETUP_PYTHON}"
    fel = _stegets_plats(
        stegen, lambda s: _ar_action(s, SETUP_PYTHON), _kor_python3_eller_make, vad
    )
    if fel:
        return fel
    steget = next(s for s in stegen if _ar_action(s, SETUP_PYTHON))
    return [
        *_efter_utcheckningen(stegen, vad),
        *_fast_med_sha(steget, vad),
        *_taggen_i_en_kommentar(text, SETUP_PYTHON),
        *_las_versionsfilen(steget, vad),
    ]


# Versionssteget kontrollerar den PATH som stegen efter det får: efter setup-python i båda
# jobben, och i Projektets kontroller också efter setup-uv (förgranskningen av PR #26).
FORE_VERSIONSSTEGET = {"projekt": (SETUP_PYTHON, SETUP_UV), "matt": (SETUP_PYTHON,)}


def _kommer_fore(stegen: list[Steg], forst: Any, sedan: Any) -> bool:
    """Första steget som uppfyller `forst` står före första steget som uppfyller `sedan`."""
    plats_forst = _forsta(stegen, forst)
    plats_sedan = _forsta(stegen, sedan)
    return plats_forst is not None and plats_sedan is not None and plats_forst < plats_sedan


def _versionssteget_efter(stegen: list[Steg], action: str, vad: str) -> list[str]:
    if not _kommer_fore(stegen, lambda s: _ar_action(s, action), _ar_versionssteget):
        return [f"{vad} står inte efter {action}"]
    return []


def fel_i_versionssteget(text: str, jobb: str) -> list[str]:
    """Felet när steget `VERSIONSSTEGET` saknas, står för sent eller står för tidigt i jobbet."""
    stegen = _stegen(text, jobb)
    vad = f"{jobb}: steget {VERSIONSSTEGET!r}"
    fel = _stegets_plats(
        stegen, _ar_versionssteget, _kor_python3_eller_make_utom_versionssteget, vad
    )
    if fel:
        return fel
    return [
        rad
        for action in FORE_VERSIONSSTEGET[jobb]
        for rad in _versionssteget_efter(stegen, action, vad)
    ]


def _with(steg: Steg) -> dict[str, Any]:
    return steg.get("with") or {}


def _samma_uses(steget: Steg, verktygets: Steg, vad: str) -> list[str]:
    if steget.get("uses") != verktygets.get("uses"):
        return [f"{vad} har inte samma uses som i verktyg: {steget.get('uses')}"]
    return []


def _samma_version(steget: Steg, verktygets: Steg, vad: str) -> list[str]:
    if _with(steget).get("version") != _with(verktygets).get("version"):
        return [f"{vad} har inte samma version som i verktyg: {_with(steget)}"]
    return []


def _samma_som_i_verktygsjobbet(steget: Steg, verktygets: Steg, vad: str) -> list[str]:
    return [*_samma_uses(steget, verktygets, vad), *_samma_version(steget, verktygets, vad)]


def _utan_python_version(steget: Steg, vad: str) -> list[str]:
    if "python-version" in _with(steget):
        return [f"{vad} har python-version, som åsidosätter {FILNAMN}"]
    return []


def fel_i_setup_uv(text: str, jobb: str) -> list[str]:
    """Felen i jobbets setup-uv, jämfört med steget i jobbet `verktyg`."""
    stegen = _stegen(text, jobb)
    vad = f"{jobb}: {SETUP_UV}"
    fel = _stegets_plats(
        stegen, lambda s: _ar_action(s, SETUP_UV), _kor_python3_eller_make_utom_versionssteget, vad
    )
    if fel:
        return fel
    steget = next(s for s in stegen if _ar_action(s, SETUP_UV))
    verktygets = next(s for s in _stegen(text, "verktyg") if _ar_action(s, SETUP_UV))
    return [
        *_samma_som_i_verktygsjobbet(steget, verktygets, vad),
        *_utan_python_version(steget, vad),
    ]


@pytest.mark.parametrize("jobb", JOBBEN_MED_SETUP_PYTHON)
def test_jobbet_installerar_tolken_med_setup_python_ur_pythonversionsfilen(jobb: str) -> None:
    fel = fel_i_setup_python(_ci_text(), jobb)
    assert fel == [], "\n".join(fel)


@pytest.mark.parametrize("jobb", JOBBEN_MED_SETUP_PYTHON)
def test_jobbet_har_ett_steg_som_faller_det_nar_python3_inte_har_filens_version(jobb: str) -> None:
    fel = fel_i_versionssteget(_ci_text(), jobb)
    assert fel == [], "\n".join(fel)


def test_projektets_kontroller_installerar_uv_som_arbetssattets_verktyg() -> None:
    fel = fel_i_setup_uv(_ci_text(), "projekt")
    assert fel == [], "\n".join(fel)


# Versionssteget körs i en temporär katalog med en egen `.python-version` och en falsk
# `python3` först i PATH, med skalet som GitHub Actions kör `run` med.


def _versionsstegets_run(jobb: str) -> str:
    stegen = [s for s in _stegen(_ci_text(), jobb) if _ar_versionssteget(s)]
    assert stegen, f"jobbet {jobb} saknar steget {VERSIONSSTEGET!r}"
    return str(stegen[0].get("run", ""))


def _kor_versionssteget(
    katalog: Path, run: str, filens_version: str, version_: str
) -> subprocess.CompletedProcess[str]:
    assert BASH is not None
    bin_ = _skriv_falsk_python(katalog / "falsk", version_)
    skriv_versionen(katalog, filens_version)
    steget = katalog / "steget.sh"
    steget.write_text(run, encoding="utf-8")
    return subprocess.run(
        [BASH, "--noprofile", "--norc", "-eo", "pipefail", str(steget)],
        cwd=katalog,
        env={"PATH": f"{bin_}:/usr/bin:/bin", "HOME": str(katalog)},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@pytest.mark.skipif(BASH is None, reason="bash är inte installerat")
@pytest.mark.parametrize("jobb", JOBBEN_MED_SETUP_PYTHON)
@pytest.mark.parametrize(
    ("filens_version", "version_"), [("3.20", "3.20.0"), ("3.20", "3.20.4"), ("3.20.5", "3.20.1")]
)
def test_versionssteget_godkanner_python3_med_filens_3_nn(
    jobb: str, filens_version: str, version_: str, tmp_path: Path
) -> None:
    """En rättelsedel i filen (`3.NN.N`) godtas, bara `3.NN` jämförs (beslut R1 punkt 4)."""
    resultat = _kor_versionssteget(tmp_path, _versionsstegets_run(jobb), filens_version, version_)
    assert resultat.returncode == 0, resultat.stdout + resultat.stderr


@pytest.mark.skipif(BASH is None, reason="bash är inte installerat")
@pytest.mark.parametrize("jobb", JOBBEN_MED_SETUP_PYTHON)
@pytest.mark.parametrize(
    ("filens_version", "version_"),
    [("3.20", "3.19.9"), ("3.20", "3.21.0"), ("3.20", "3.2.0"), ("3.20.5", "3.9.6")],
)
def test_versionssteget_faller_jobbet_for_en_aldre_eller_nyare_python3(
    jobb: str, filens_version: str, version_: str, tmp_path: Path
) -> None:
    resultat = _kor_versionssteget(tmp_path, _versionsstegets_run(jobb), filens_version, version_)
    assert resultat.returncode != 0, resultat.stdout + resultat.stderr


# Motproven: kontrollerna körs mot påhittade flöden med en påhittad SHA och påhittade versioner,
# så att provet visar att det fäller det förbjudna.
PAHITTAD_SHA = "0123456789abcdef0123456789abcdef01234567"
PAHITTADE_STEG = {
    "utcheckningen": f"      - uses: {UTCHECKNINGEN}@{PAHITTAD_SHA} # v9\n",
    "setup-python": (
        f"      - uses: {SETUP_PYTHON}@{PAHITTAD_SHA} # v9\n"
        f"        with:\n          python-version-file: {FILNAMN}\n"
    ),
    "versionssteget": f"      - name: {VERSIONSSTEGET}\n        run: python3 --version\n",
    "setup-uv": (
        f'      - uses: {SETUP_UV}@{PAHITTAD_SHA} # v9\n        with:\n          version: "9.9.9"\n'
    ),
    "make": "      - name: make check\n        run: make check\n",
    "python3": "      - name: Kommentaren\n        run: python3 scripts/matt.py kommentar\n",
}
# Projektets kontroller har ett eget setup-uv-steg, så att motproven kan byta bara det.
PAHITTADE_STEG["setup-uv-projekt"] = PAHITTADE_STEG["setup-uv"]
GILTIGA_JOBB = {
    "verktyg": ["utcheckningen", "setup-uv"],
    "projekt": ["utcheckningen", "setup-python", "setup-uv-projekt", "versionssteget", "make"],
    "matt": ["utcheckningen", "setup-python", "versionssteget", "python3"],
}
KONTROLLERNA = {
    "setup-python": fel_i_setup_python,
    "versionssteget": fel_i_versionssteget,
    "setup-uv": fel_i_setup_uv,
}


def _pahittat_flode(jobben: dict[str, list[str]], ersatta: dict[str, str]) -> str:
    stegen = {**PAHITTADE_STEG, **ersatta}
    return "jobs:\n" + "".join(
        f"  {jobb}:\n    steps:\n" + "".join(stegen[s] for s in lista)
        for jobb, lista in jobben.items()
    )


def _utan(jobb: str, steg: str) -> dict[str, list[str]]:
    return {**GILTIGA_JOBB, jobb: [s for s in GILTIGA_JOBB[jobb] if s != steg]}


def _sist(jobb: str, steg: str) -> dict[str, list[str]]:
    return {**GILTIGA_JOBB, jobb: [*_utan(jobb, steg)[jobb], steg]}


@pytest.mark.parametrize(
    ("kontroll", "jobb"),
    [*(("setup-python", j) for j in JOBBEN_MED_SETUP_PYTHON)]
    + [*(("versionssteget", j) for j in JOBBEN_MED_SETUP_PYTHON)]
    + [("setup-uv", "projekt")],
)
def test_kontrollerna_godtar_ett_flode_som_foljer_beslutet(kontroll: str, jobb: str) -> None:
    assert KONTROLLERNA[kontroll](_pahittat_flode(GILTIGA_JOBB, {}), jobb) == []


SETUP_PYTHON_MED_VERSION = (
    f"      - uses: {SETUP_PYTHON}@{PAHITTAD_SHA} # v9\n"
    '        with:\n          python-version: "7.42"\n'
)
SETUP_PYTHON_MED_TAGG = (
    f"      - uses: {SETUP_PYTHON}@v9\n        with:\n          python-version-file: {FILNAMN}\n"
)
SETUP_PYTHON_UTAN_KOMMENTAR = (
    f"      - uses: {SETUP_PYTHON}@{PAHITTAD_SHA}\n"
    f"        with:\n          python-version-file: {FILNAMN}\n"
)
SETUP_UV_MED_ANNAN_VERSION = (
    f'      - uses: {SETUP_UV}@{PAHITTAD_SHA} # v9\n        with:\n          version: "9.9.8"\n'
)
SETUP_UV_MED_ANNAN_SHA = (
    f'      - uses: {SETUP_UV}@{"f" * 40} # v9\n        with:\n          version: "9.9.9"\n'
)
SETUP_UV_MED_PYTHON_VERSION = (
    f"      - uses: {SETUP_UV}@{PAHITTAD_SHA} # v9\n"
    f'        with:\n          version: "9.9.9"\n          python-version: "7.42"\n'
)


def _flode_med(ersatta: dict[str, str]) -> str:
    return _pahittat_flode(GILTIGA_JOBB, ersatta)


def _flode_utan(jobb: str, steg: str) -> str:
    return _pahittat_flode(_utan(jobb, steg), {})


def _flode_med_steget_sist(jobb: str, steg: str) -> str:
    return _pahittat_flode(_sist(jobb, steg), {})


def _flode_i_ordningen(jobb: str, ordningen: list[str]) -> str:
    return _pahittat_flode({**GILTIGA_JOBB, jobb: ordningen}, {})


SETUP_PYTHON_FORE_UTCHECKNINGEN = _flode_i_ordningen(
    "projekt", ["setup-python", "utcheckningen", "make"]
)
FORBJUDNA_FLODEN = {
    "setup-python-saknas-projekt": (
        "setup-python",
        "projekt",
        _flode_utan("projekt", "setup-python"),
        "saknas",
    ),
    "setup-python-saknas-matt": (
        "setup-python",
        "matt",
        _flode_utan("matt", "setup-python"),
        "saknas",
    ),
    "setup-python-efter-make": (
        "setup-python",
        "projekt",
        _flode_med_steget_sist("projekt", "setup-python"),
        "står efter",
    ),
    "setup-python-efter-python3": (
        "setup-python",
        "matt",
        _flode_med_steget_sist("matt", "setup-python"),
        "står efter",
    ),
    "setup-python-fore-utcheckningen": (
        "setup-python",
        "projekt",
        SETUP_PYTHON_FORE_UTCHECKNINGEN,
        "inte efter utcheckningen",
    ),
    "setup-python-med-python-version-projekt": (
        "setup-python",
        "projekt",
        _flode_med({"setup-python": SETUP_PYTHON_MED_VERSION}),
        "läser inte",
    ),
    "setup-python-med-python-version-matt": (
        "setup-python",
        "matt",
        _flode_med({"setup-python": SETUP_PYTHON_MED_VERSION}),
        "läser inte",
    ),
    "setup-python-med-tagg": (
        "setup-python",
        "matt",
        _flode_med({"setup-python": SETUP_PYTHON_MED_TAGG}),
        "SHA på 40",
    ),
    "setup-python-utan-kommentar": (
        "setup-python",
        "matt",
        _flode_med({"setup-python": SETUP_PYTHON_UTAN_KOMMENTAR}),
        "taggen",
    ),
    "setup-uv-saknas": (
        "setup-uv",
        "projekt",
        _flode_utan("projekt", "setup-uv-projekt"),
        "saknas",
    ),
    "setup-uv-efter-make": (
        "setup-uv",
        "projekt",
        _flode_med_steget_sist("projekt", "setup-uv-projekt"),
        "står efter",
    ),
    "setup-uv-annan-version": (
        "setup-uv",
        "projekt",
        _flode_med({"setup-uv-projekt": SETUP_UV_MED_ANNAN_VERSION}),
        "samma version",
    ),
    "setup-uv-annan-sha": (
        "setup-uv",
        "projekt",
        _flode_med({"setup-uv-projekt": SETUP_UV_MED_ANNAN_SHA}),
        "samma uses",
    ),
    "setup-uv-med-python-version": (
        "setup-uv",
        "projekt",
        _flode_med({"setup-uv-projekt": SETUP_UV_MED_PYTHON_VERSION}),
        "python-version",
    ),
    "versionssteget-saknas-projekt": (
        "versionssteget",
        "projekt",
        _flode_utan("projekt", "versionssteget"),
        "saknas",
    ),
    "versionssteget-saknas-matt": (
        "versionssteget",
        "matt",
        _flode_utan("matt", "versionssteget"),
        "saknas",
    ),
    "versionssteget-efter-make": (
        "versionssteget",
        "projekt",
        _flode_med_steget_sist("projekt", "versionssteget"),
        "står efter",
    ),
    "versionssteget-efter-python3": (
        "versionssteget",
        "matt",
        _flode_med_steget_sist("matt", "versionssteget"),
        "står efter",
    ),
    "versionssteget-fore-setup-python-projekt": (
        "versionssteget",
        "projekt",
        _flode_i_ordningen(
            "projekt",
            ["utcheckningen", "versionssteget", "setup-python", "setup-uv-projekt", "make"],
        ),
        f"inte efter {SETUP_PYTHON}",
    ),
    "versionssteget-fore-setup-python-matt": (
        "versionssteget",
        "matt",
        _flode_i_ordningen("matt", ["utcheckningen", "versionssteget", "setup-python", "python3"]),
        f"inte efter {SETUP_PYTHON}",
    ),
    "versionssteget-fore-setup-uv-projekt": (
        "versionssteget",
        "projekt",
        _flode_i_ordningen(
            "projekt",
            ["utcheckningen", "setup-python", "versionssteget", "setup-uv-projekt", "make"],
        ),
        f"inte efter {SETUP_UV}",
    ),
}


@pytest.mark.parametrize(
    ("kontroll", "jobb", "flodet", "felet"), FORBJUDNA_FLODEN.values(), ids=FORBJUDNA_FLODEN.keys()
)
def test_kontrollerna_faller_ett_flode_som_bryter_mot_beslutet(
    kontroll: str, jobb: str, flodet: str, felet: str
) -> None:
    fel = KONTROLLERNA[kontroll](flodet, jobb)
    assert any(felet in rad for rad in fel), fel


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

# `3.NN` eller `3.NN.N`, där rättelsedelen har en eller flera siffror, med bara ASCII-siffror
# (beslut R1 punkt 4).
FORMATET = re.compile(r"3\.[0-9][0-9](\.[0-9]+)?\n?")


def _godtas_av_formatprovet(innehall: bytes) -> bool:
    """Filens byte som strikt UTF-8, så att `\r` inte blir radslut."""
    try:
        return bool(FORMATET.fullmatch(innehall.decode("utf-8")))
    except UnicodeDecodeError:
        return False


def test_pythonversionsfilen_finns_i_roten_med_formatet_3_nn_eller_3_nn_n() -> None:
    innehall = (ROT / FILNAMN).read_bytes()
    assert _godtas_av_formatprovet(innehall), repr(innehall)


@pytest.mark.parametrize("fall", [f for f in FELAKTIGA if f != "saknad-fil"])
def test_formatprovet_godtar_inte_de_felaktiga_innehallen(fall: str) -> None:
    innehall = filens_byte(felaktigt_innehall(fall))
    assert innehall is not None
    assert not _godtas_av_formatprovet(innehall)


@pytest.mark.parametrize("rattelse", GILTIGA_RATTELSEDELAR, ids=GILTIGA_FORMAT)
def test_formatprovet_godtar_3_nn_och_3_nn_n(rattelse: str) -> None:
    innehall = filens_byte(med_rattelse(version(), rattelse))
    assert innehall is not None
    assert _godtas_av_formatprovet(innehall)


# Vaktprovet (beslut R1 punkt 4). Det söker bara i arbetssättets filer, som hänvisar till
# `.python-version` i stället för att upprepa versionen. README.md får ha den på versionsraden,
# som beskriver vad varje version av mallen innehöll. Beslutet R1 ligger utanför, under
# `specs/`, och har versionen som historik. Projektets egna verktygsfiler (`pyproject.toml`,
# `uv.lock`, `ruff.toml`) kan inte hänvisa till en annan fil, upprepar versionen och ändras vid
# ett byte.
ARBETSSATTETS_KATALOGER = ("scripts/", "agent/", ".claude/", ".github/", "docs/", "tests/unit/")
ARBETSSATTETS_FILER = frozenset({"README.md", "CLAUDE.md"})
README_VERSIONSRAD = "Version "


def _monstret(version: str) -> re.Pattern[str]:
    """Versionen efter `python`, `python `, `Python `, `python@` eller `python3` (med eller
    utan backticks och mellanslag), i `sys.version_info` och i taggar som `py` och `cp` följt
    av siffrorna (beslut R1 punkt 4).

    Ett ensamt decimaltal (`pris == 7.42`) och ett annat tal (`3.120`) räknas inte.
    """
    huvud, del_ = version.split(".")
    return re.compile(
        rf"(?:python[ @]?|Python |`?python3`?\s*){huvud}\.{del_}(?!\d)"
        rf"|\(\s*{huvud}\s*,\s*{del_}\s*[,)]"
        rf"|\b(?:py|cp){huvud}{del_}\b"
    )


def _ar_arbetssattets(fil: str) -> bool:
    return fil in ARBETSSATTETS_FILER or fil.startswith(ARBETSSATTETS_KATALOGER)


def _repots_filer(rot: Path) -> list[str]:
    """Arbetssättets filer i git och de nya som inte är ignorerade."""
    kommando = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    utdata = subprocess.run(kommando, cwd=rot, capture_output=True, text=True, check=True).stdout
    filerna = [fil for fil in utdata.split("\0") if fil]
    return [fil for fil in filerna if _ar_arbetssattets(fil) and (rot / fil).is_file()]


def _raderna(rot: Path, fil: str) -> list[str]:
    try:
        return (rot / fil).read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        return []


def _ar_readmes_versionsrad(fil: str, rad: str) -> bool:
    return fil == "README.md" and rad.startswith(README_VERSIONSRAD)


def _hardkodade_i(rot: Path, fil: str, monstret: re.Pattern[str]) -> list[str]:
    return [
        f"{fil}:{nummer}: {rad.strip()}"
        for nummer, rad in enumerate(_raderna(rot, fil), start=1)
        if monstret.search(rad) and not _ar_readmes_versionsrad(fil, rad)
    ]


def hardkodade(version: str, rot: Path = ROT) -> list[str]:
    """Raderna i arbetssättets filer som har versionen hårdkodad."""
    monstret = _monstret(version)
    return [rad for fil in _repots_filer(rot) for rad in _hardkodade_i(rot, fil, monstret)]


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
        ("runtime python7.42", True),
        ("Python 7.42", True),
        ("python@7.42", True),
        ("assert pris == 7.42", False),
        ("python 7.42", True),
        ("kräver `python3` 7.42 eller nyare", True),
        ("python3 7.42", True),
        ("python37.42", True),
        ("pris = 3 7.42", False),
        ("avsnitt 7.42", False),
    ],
)
def test_vaktprovet_kanner_igen_versionen_men_inte_andra_tal(rad: str, hardkodad: bool) -> None:
    """Med en påhittad version, så att tabellen inte själv blir ett fynd."""
    assert bool(_monstret("7.42").search(rad)) is hardkodad


# En påhittad version, så att filerna inte själva blir fynd i repot.
KRAVRADEN = 'requires-python = ">=7.42"\n'
MALRADEN = 'target-version = "py742"\n'
HJULRADEN = (
    'wheels = [{ url = "https://example.com/paket-1.0-cp742-cp742-macosx_11_0_arm64.whl" }]\n'
)
PROJEKTETS_VERKTYGSFILER = {
    "pyproject.toml": KRAVRADEN,
    "uv.lock": KRAVRADEN + HJULRADEN,
    "ruff.toml": MALRADEN,
}


def _skriv_filerna(rot: Path, filerna: dict[str, str]) -> None:
    for namn, text in filerna.items():
        (rot / namn).parent.mkdir(parents=True, exist_ok=True)
        (rot / namn).write_text(text, encoding="utf-8")


def test_vaktprovet_godtar_versionen_i_projektets_verktygsfiler_men_inte_i_arbetssattets(
    tmp_path: Path,
) -> None:
    """Samma rad som i `ruff.toml` blir ett fynd i `scripts/` (beslut R1 punkt 4)."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    _skriv_filerna(tmp_path, {**PROJEKTETS_VERKTYGSFILER, "scripts/verktyg.toml": MALRADEN})

    assert hardkodade("7.42", tmp_path) == ['scripts/verktyg.toml:1: target-version = "py742"']


# --- target-version i ruff.toml ---------------------------------------------------------------
# ruff läser inte `.python-version`, så `target-version` i `ruff.toml` upprepar versionen, och
# provet fallerar om värdet inte stämmer med filen (beslut R1 punkt 5).
RUFF_TOML = "ruff.toml"


def _ruffs_malversion(rot: Path) -> str | None:
    """`target-version` i `ruff.toml` i `rot`, eller None när filen saknas."""
    fil = rot / RUFF_TOML
    if not fil.is_file():
        return None
    return str(tomllib.loads(fil.read_text(encoding="utf-8")).get("target-version", ""))


def malversionen_avviker(rot: Path, version: str) -> str | None:
    """Felet när `target-version` i `ruff.toml` inte är versionen `3.NN` skriven som `py3NN`."""
    malversion = _ruffs_malversion(rot)
    if malversion is None:
        return f"{RUFF_TOML} saknas i repots rot (R1 punkt 5)"
    vantad = "py" + version.replace(".", "")
    if malversion != vantad:
        return f'target-version i {RUFF_TOML} är "{malversion}", {FILNAMN} kräver "{vantad}"'
    return None


def test_ruffs_target_version_stammer_med_pythonversionsfilen() -> None:
    fel = malversionen_avviker(ROT, version())
    assert fel is None, fel


@pytest.mark.parametrize(
    ("version_", "fel"),
    [
        ("7.42", None),
        ("7.43", f'target-version i {RUFF_TOML} är "py742", {FILNAMN} kräver "py743"'),
    ],
)
def test_ruffprovet_faller_en_annan_target_version(
    tmp_path: Path, version_: str, fel: str | None
) -> None:
    """Med en påhittad version, så att provet inte själv blir ett fynd för vaktprovet."""
    _skriv_filerna(tmp_path, {RUFF_TOML: MALRADEN})
    assert malversionen_avviker(tmp_path, version_) == fel


def test_ruffprovet_faller_en_saknad_ruff_toml(tmp_path: Path) -> None:
    assert malversionen_avviker(tmp_path, "7.42") == "ruff.toml saknas i repots rot (R1 punkt 5)"
