"""Lint och formatering med ruff (beslut R1 punkt 5, issue #17).

`ruff.toml` i repots rot är den enda ruffkonfigurationen, med reglerna och radlängden i
beslutet. Ruffversionen är fast och står på tre ställen som provet håller lika:
`required-version` i `ruff.toml`, steget i jobbet *Arbetssättets verktyg* och målet `lint` i
Makefile-exemplet i `docs/grindar.md`. Att `target-version` stämmer med `.python-version`
prövas i `test_pythonversion.py`.
"""

from __future__ import annotations

import re
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

ROT = Path(__file__).resolve().parents[2]
RUFF_TOML = Path("ruff.toml")
CI = Path(".github/workflows/ci.yml")
GRINDAR = Path("docs/grindar.md")

REGLERNA = {"E", "F", "W", "I", "UP", "B"}
RADLANGDEN = 100
# Inställningar som undantar fynd eller filer, eller hämtar regler från en annan fil. Fynden
# rättas i koden, utan undantag i konfigurationen (beslut R1 punkt 5). Värdet efter nyckeln är
# ett giltigt TOML-värde som proven nedan skriver i en temporär ruff.toml.
UNDANTAGEN = {
    "ignore": '["E501"]',
    "extend-ignore": '["E501"]',
    "per-file-ignores": '{ "tests/*" = ["E402"] }',
    "extend-per-file-ignores": '{ "tests/*" = ["E402"] }',
}
UNDANTAGNA_FILER = {
    "exclude": '["tests"]',
    "extend-exclude": '["tests"]',
    "force-exclude": "true",
    "include": '["src/*.py"]',
    "extend-include": '["*.ipynb"]',
}
ANDRA_KONFIGURATIONER = {"extend": '"annan/ruff.toml"', "extend-select": '["D"]'}
FORBJUDNA_NYCKLAR = UNDANTAGEN | UNDANTAGNA_FILER | ANDRA_KONFIGURATIONER
# Tabellerna där nycklarna söks: toppnivån, [lint] och [format].
TABELLERNA = ("", "lint", "format")

WITH_RUFF = re.compile(r"--with\s+ruff==(\S+)")
EXAKT_VERSION = re.compile(r"==(\d+\.\d+\.\d+)")


# --- Läsa ställena ----------------------------------------------------------------------------


def _ruff_toml(rot: Path = ROT) -> dict[str, Any]:
    fil = rot / RUFF_TOML
    assert fil.is_file(), "ruff.toml saknas i repots rot (R1 punkt 5)"
    return tomllib.loads(fil.read_text(encoding="utf-8"))


def _verktygsjobbets_text(rot: Path = ROT) -> str:
    flodet: dict[str, Any] = yaml.safe_load((rot / CI).read_text(encoding="utf-8"))
    stegen = flodet["jobs"]["verktyg"]["steps"]
    return "\n".join(str(steg.get("run", "")) for steg in stegen)


def _lintmalet(rot: Path = ROT) -> str:
    """Målet lint i det första make-blocket under rubriken om Makefile och CI."""
    avsnittet = (rot / GRINDAR).read_text(encoding="utf-8").split("## Makefile och CI", 1)[-1]
    blocket = re.search(r"```make\n(.*?)```", avsnittet, re.DOTALL)
    assert blocket, "docs/grindar.md saknar Makefile-exemplet"
    malet = re.search(r"^lint:.*\n((?:\t.*\n)*)", blocket.group(1), re.MULTILINE)
    assert malet, "Makefile-exemplet saknar målet lint"
    return malet.group(0)


def _kravda_versionen(rot: Path) -> str | None:
    """Versionen i `required-version = "==X.Y.Z"`, eller None i ett annat format."""
    kravet = EXAKT_VERSION.fullmatch(str(_ruff_toml(rot).get("required-version", "")))
    return kravet.group(1) if kravet else None


def _with_ruff(text: str) -> str | None:
    """Versionen i `--with ruff==X.Y.Z`, eller None när den saknas eller skiljer sig i texten."""
    versionerna = set(WITH_RUFF.findall(text))
    return versionerna.pop() if len(versionerna) == 1 else None


def ruffversionerna(rot: Path = ROT) -> dict[str, str | None]:
    """Ruffversionen på vart och ett av ställena som låser den."""
    return {
        "required-version i ruff.toml": _kravda_versionen(rot),
        "steget i Arbetssättets verktyg": _with_ruff(_verktygsjobbets_text(rot)),
        "målet lint i docs/grindar.md": _with_ruff(_lintmalet(rot)),
    }


def versionerna_ar_lika(versionerna: dict[str, str | None]) -> bool:
    return None not in versionerna.values() and len(set(versionerna.values())) == 1


# --- Versionen är densamma på alla ställen ----------------------------------------------------


def test_ruffversionen_ar_densamma_i_ruff_toml_ci_och_makefile_exemplet() -> None:
    versionerna = ruffversionerna()
    assert versionerna_ar_lika(versionerna), versionerna


def _rader(mallen: str, versionerna: str) -> str:
    """En rad ur mallen per version, med versionerna kommaseparerade."""
    return "".join(mallen.format(version) for version in versionerna.split(","))


def _skriv_stallena(rot: Path, stallena: tuple[str, str, str]) -> None:
    """Ställena i ordningen `required-version`, CI-steget och målet lint.

    CI-steget och målet lint får en rad per version när versionerna är kommaseparerade.
    """
    kravet, ci, lint = stallena
    ci_raderna = _rader("      - run: uv run --no-project --with ruff=={} ruff check\n", ci)
    lint_raderna = _rader("\tuv run --with ruff=={} ruff format --check\n", lint)
    filerna = {
        RUFF_TOML: f'required-version = "{kravet}"\n',
        CI: f"jobs:\n  verktyg:\n    steps:\n{ci_raderna}",
        GRINDAR: f"## Makefile och CI\n\n```make\nlint:\n{lint_raderna}```\n",
    }
    for namn, text in filerna.items():
        (rot / namn).parent.mkdir(parents=True, exist_ok=True)
        (rot / namn).write_text(text, encoding="utf-8")


@pytest.mark.parametrize(
    ("stallena", "lika"),
    [
        (("==1.2.3", "1.2.3", "1.2.3"), True),
        (("==1.2.4", "1.2.3", "1.2.3"), False),
        (("==1.2.3", "1.2.4", "1.2.3"), False),
        (("==1.2.3", "1.2.3", "1.2.4"), False),
        ((">=1.2.3", "1.2.3", "1.2.3"), False),
        (("1.2.3", "1.2.3", "1.2.3"), False),
        (("==1.2.3", "1.2.3,1.2.3", "1.2.3,1.2.3"), True),
        (("==1.2.3", "1.2.3,1.2.4", "1.2.3"), False),
        (("==1.2.3", "1.2.3", "1.2.3,1.2.4"), False),
    ],
    ids=[
        "lika",
        "ruff-toml",
        "ci",
        "makefile",
        "inte-exakt",
        "utan-likhetstecken",
        "lika-pa-flera-rader",
        "ci-tva-versioner",
        "makefile-tva-versioner",
    ],
)
def test_ruffprovet_faller_en_avvikande_version(
    tmp_path: Path, stallena: tuple[str, str, str], lika: bool
) -> None:
    """Med påhittade versioner i en temporär katalog."""
    _skriv_stallena(tmp_path, stallena)
    assert versionerna_ar_lika(ruffversionerna(tmp_path)) is lika


# --- Reglerna och CI-steget -------------------------------------------------------------------


def test_ruff_toml_har_reglerna_och_radlangden_i_beslutet() -> None:
    konfigurationen = _ruff_toml()
    assert konfigurationen.get("line-length") == RADLANGDEN
    assert set(konfigurationen.get("lint", {}).get("select", [])) == REGLERNA


def _tabellen(konfigurationen: dict[str, Any], tabell: str) -> dict[str, Any]:
    return konfigurationen.get(tabell, {}) if tabell else konfigurationen


def _undantagen_i(konfigurationen: dict[str, Any]) -> list[str]:
    """De förbjudna nycklarna, som `tabell.nyckel`, i toppnivån, `[lint]` och `[format]`."""
    return [
        f"{tabell}.{nyckel}".lstrip(".")
        for tabell in TABELLERNA
        for nyckel in FORBJUDNA_NYCKLAR
        if nyckel in _tabellen(konfigurationen, tabell)
    ]


def test_ruff_toml_har_inga_undantag() -> None:
    assert _undantagen_i(_ruff_toml()) == []


@pytest.mark.parametrize("tabell", TABELLERNA, ids=["toppniva", "lint", "format"])
@pytest.mark.parametrize("nyckel", list(FORBJUDNA_NYCKLAR))
def test_undantagsprovet_faller_ett_undantag(tmp_path: Path, nyckel: str, tabell: str) -> None:
    """En temporär ruff.toml med just det här undantaget."""
    rubriken = f"[{tabell}]\n" if tabell else ""
    undantaget = f"{rubriken}{nyckel} = {FORBJUDNA_NYCKLAR[nyckel]}\n"
    (tmp_path / RUFF_TOML).write_text(undantaget, encoding="utf-8")
    forvantat = f"{tabell}.{nyckel}" if tabell else nyckel
    assert _undantagen_i(_ruff_toml(tmp_path)) == [forvantat]


@pytest.mark.parametrize("kommandot", ["ruff check", "ruff format --check"])
def test_ci_jobbet_kor_ruff(kommandot: str) -> None:
    assert kommandot in _verktygsjobbets_text()


# --- Den enda ruffkonfigurationen -------------------------------------------------------------


def _repots_filer(rot: Path = ROT) -> list[Path]:
    """Filerna i git och de nya som inte är ignorerade."""
    kommando = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    utdata = subprocess.run(kommando, cwd=rot, capture_output=True, text=True, check=True).stdout
    return [Path(fil) for fil in utdata.split("\0") if fil and (rot / fil).is_file()]


def _har_ruffinstallningar(fil: Path) -> bool:
    if fil.name in {"ruff.toml", ".ruff.toml"}:
        return fil != RUFF_TOML
    if fil.name != "pyproject.toml":
        return False
    return "ruff" in tomllib.loads((ROT / fil).read_text(encoding="utf-8")).get("tool", {})


def test_ruff_toml_i_roten_ar_den_enda_ruffkonfigurationen() -> None:
    assert [str(fil) for fil in _repots_filer() if _har_ruffinstallningar(fil)] == []
