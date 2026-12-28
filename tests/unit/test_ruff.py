"""Lint och formatering med ruff (beslut R1 punkt 5, issue #17).

`ruff.toml` i repots rot är den enda ruffkonfigurationen, med reglerna och radlängden i
beslutet. Ruffversionen är fast och står på tre ställen som provet håller lika:
`required-version` i `ruff.toml`, steget i jobbet *Arbetssättets verktyg* och målet `lint` i
Makefile-exemplet i `docs/grindar.md`. Att `target-version` stämmer med `.python-version`
prövas i `test_pythonversion.py`.

Ruffsteget i jobbet kör exakt beslutets två rader, så att inget på raderna eller runt dem kan
dölja ett fynd (issue #35). Nycklarna som kan dölja ett fel prövas i `test_ci_stegvillkor.py`.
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
# E501 använder max-line-length före line-length (docs.astral.sh/ruff/settings), så båda
# nycklarna undantar långa rader. ruff läser dem i [lint.pycodestyle] och fortfarande i den
# föråldrade [pycodestyle] på toppnivån.
PYCODESTYLE_UNDANTAGEN = {"max-line-length": "120", "ignore-overlong-task-comments": "true"}
FORBJUDNA_PER_TABELL = {tabell: FORBJUDNA_NYCKLAR for tabell in TABELLERNA} | {
    "lint.pycodestyle": PYCODESTYLE_UNDANTAGEN,
    "pycodestyle": PYCODESTYLE_UNDANTAGEN,
}
UNDANTAGSFALLEN = [
    (tabell, nyckel, varde)
    for tabell, nycklarna in FORBJUDNA_PER_TABELL.items()
    for nyckel, varde in nycklarna.items()
]

WITH_RUFF = re.compile(r"--with\s+ruff==(\S+)")
EXAKT_VERSION = re.compile(r"==(\d+\.\d+\.\d+)")

# Ruffstegets rader i beslutet, med … i stället för versionen, som versionsprovet håller lika.
RUFFRADERNA = [
    "uv run --no-project --with ruff==… ruff check .",
    "uv run --no-project --with ruff==… ruff format --check .",
]
RUFFVERSIONEN = re.compile(r"(?<=--with ruff==)\d+\.\d+\.\d+(?= )")


# --- Läsa ställena ----------------------------------------------------------------------------


def _ruff_toml(rot: Path = ROT) -> dict[str, Any]:
    fil = rot / RUFF_TOML
    assert fil.is_file(), "ruff.toml saknas i repots rot (R1 punkt 5)"
    return tomllib.loads(fil.read_text(encoding="utf-8"))


def _verktygsjobbets_kommandon(rot: Path = ROT) -> list[str]:
    """Texten i `run` för vart och ett av stegen, tom för ett steg utan `run`."""
    flodet: dict[str, Any] = yaml.safe_load((rot / CI).read_text(encoding="utf-8"))
    stegen = flodet["jobs"].get("verktyg", {}).get("steps", [])
    return [str(steg.get("run", "")) for steg in stegen]


def _verktygsjobbets_text(rot: Path = ROT) -> str:
    return "\n".join(_verktygsjobbets_kommandon(rot))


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


def _skriv_filer(rot: Path, filerna: dict[Path, str]) -> None:
    for namn, text in filerna.items():
        (rot / namn).parent.mkdir(parents=True, exist_ok=True)
        (rot / namn).write_text(text, encoding="utf-8")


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
    _skriv_filer(rot, filerna)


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


def _tabellen(konfigurationen: dict[str, Any], tabell: str) -> dict[str, Any]:
    """Tabellen `tabell` (punktseparerad, tom för toppnivån), eller en tom tabell."""
    for delen in filter(None, tabell.split(".")):
        konfigurationen = konfigurationen.get(delen, {})
    return konfigurationen


def _foljer_beslutet(konfigurationen: dict[str, Any]) -> bool:
    """Radlängden och reglerna i beslutet R1 punkt 5."""
    reglerna = set(_tabellen(konfigurationen, "lint").get("select", []))
    return konfigurationen.get("line-length") == RADLANGDEN and reglerna == REGLERNA


def test_ruff_toml_har_reglerna_och_radlangden_i_beslutet() -> None:
    konfigurationen = _ruff_toml()
    assert _foljer_beslutet(konfigurationen), konfigurationen


@pytest.mark.parametrize(
    ("ruff_toml", "foljer"),
    [
        ('line-length = 100\n[lint]\nselect = ["E", "F", "W", "I", "UP", "B"]\n', True),
        ('line-length = 120\n[lint]\nselect = ["E", "F", "W", "I", "UP", "B"]\n', False),
        ('[lint]\nselect = ["E", "F", "W", "I", "UP", "B"]\n', False),
        ('line-length = 100\n[lint]\nselect = ["E", "F", "W", "I", "UP", "B", "D"]\n', False),
        ('line-length = 100\n[lint]\nselect = ["E", "F", "W", "I", "UP"]\n', False),
        ("line-length = 100\n", False),
    ],
    ids=[
        "beslutet",
        "fel-radlangd",
        "utan-radlangd",
        "en-regel-for-mycket",
        "en-regel-for-lite",
        "utan-regler",
    ],
)
def test_regelprovet_faller_en_avvikelse_fran_beslutet(
    tmp_path: Path, ruff_toml: str, foljer: bool
) -> None:
    """En temporär ruff.toml med påhittade avvikelser."""
    _skriv_filer(tmp_path, {RUFF_TOML: ruff_toml})
    assert _foljer_beslutet(_ruff_toml(tmp_path)) is foljer


def _undantagen_i(konfigurationen: dict[str, Any]) -> list[str]:
    """De förbjudna nycklarna, som `tabell.nyckel`, i tabellerna där de söks."""
    return [
        f"{tabell}.{nyckel}".lstrip(".")
        for tabell, nycklarna in FORBJUDNA_PER_TABELL.items()
        for nyckel in nycklarna
        if nyckel in _tabellen(konfigurationen, tabell)
    ]


def test_ruff_toml_har_inga_undantag() -> None:
    assert _undantagen_i(_ruff_toml()) == []


@pytest.mark.parametrize(
    ("tabell", "nyckel", "varde"),
    UNDANTAGSFALLEN,
    ids=[f"{tabell or 'toppniva'}-{nyckel}" for tabell, nyckel, _ in UNDANTAGSFALLEN],
)
def test_undantagsprovet_faller_ett_undantag(
    tmp_path: Path, tabell: str, nyckel: str, varde: str
) -> None:
    """En temporär ruff.toml med just det här undantaget."""
    rubriken = f"[{tabell}]\n" if tabell else ""
    _skriv_filer(tmp_path, {RUFF_TOML: f"{rubriken}{nyckel} = {varde}\n"})
    forvantat = f"{tabell}.{nyckel}" if tabell else nyckel
    assert _undantagen_i(_ruff_toml(tmp_path)) == [forvantat]


@pytest.mark.parametrize("kommandot", ["ruff check", "ruff format --check"])
def test_ci_jobbet_kor_ruff(kommandot: str) -> None:
    assert kommandot in _verktygsjobbets_text()


def _ci_med_steg(jobbet: str, kommandona: list[str]) -> str:
    stegen = "".join(f"      - run: uv run ruff {kommandot} .\n" for kommandot in kommandona)
    return f"jobs:\n  {jobbet}:\n    steps:\n{stegen}"


@pytest.mark.parametrize(
    ("flodet", "kommandot", "kors"),
    [
        (_ci_med_steg("verktyg", ["check", "format --check"]), "ruff check", True),
        (_ci_med_steg("verktyg", ["check", "format --check"]), "ruff format --check", True),
        (_ci_med_steg("verktyg", ["format --check"]), "ruff check", False),
        (_ci_med_steg("verktyg", ["check"]), "ruff format --check", False),
        (_ci_med_steg("verktyg", ["check", "format"]), "ruff format --check", False),
        (_ci_med_steg("annat", ["check", "format --check"]), "ruff check", False),
        (_ci_med_steg("annat", ["check", "format --check"]), "ruff format --check", False),
    ],
    ids=[
        "check-finns",
        "format-check-finns",
        "utan-check",
        "utan-format-check",
        "format-utan-check",
        "check-i-ett-annat-jobb",
        "format-check-i-ett-annat-jobb",
    ],
)
def test_ci_provet_faller_ett_jobb_utan_ruff(
    tmp_path: Path, flodet: str, kommandot: str, kors: bool
) -> None:
    """Ett temporärt CI-flöde med påhittade steg."""
    _skriv_filer(tmp_path, {CI: flodet})
    assert (kommandot in _verktygsjobbets_text(tmp_path)) is kors


# --- Ruffsteget kör exakt beslutets rader -----------------------------------------------------


def ruffstegens_rader(rot: Path = ROT) -> list[list[str]]:
    """Alla rader i vart och ett av stegen som nämner ruff, med … i stället för versionen."""
    return [
        RUFFVERSIONEN.sub("…", kommandona).splitlines()
        for kommandona in _verktygsjobbets_kommandon(rot)
        if re.search(r"\bruff\b", kommandona)
    ]


def test_ruffsteget_kor_exakt_beslutets_tva_rader() -> None:
    assert ruffstegens_rader() == [RUFFRADERNA]


CHECK, FORMAT = (raden.replace("…", "1.2.3") for raden in RUFFRADERNA)


def _ci_med_rader(stegen: list[list[str]], jobbet: str = "verktyg") -> str:
    """Ett flöde där jobbet har ett steg per lista med rader."""
    texterna = [
        "      - run: |\n" + "".join(f"          {raden}\n" for raden in raderna)
        for raderna in stegen
    ]
    return f"jobs:\n  {jobbet}:\n    steps:\n{''.join(texterna)}"


def test_radprovet_godtar_beslutets_rader_bredvid_andra_steg(tmp_path: Path) -> None:
    _skriv_filer(tmp_path, {CI: _ci_med_rader([["prov"], [CHECK, FORMAT], ["lint"]])})
    assert ruffstegens_rader(tmp_path) == [RUFFRADERNA]


@pytest.mark.parametrize(
    "stegen",
    [
        [[f"{CHECK} || true", FORMAT]],
        [[CHECK, f"{FORMAT} || true"]],
        [[f"{CHECK}; true", FORMAT]],
        [[CHECK, f"{FORMAT}; true"]],
        [[f"{CHECK} | cat", FORMAT]],
        [[CHECK, f"{FORMAT} | cat"]],
        [[f"{CHECK} --exit-zero", FORMAT]],
        [["set +e", CHECK, FORMAT]],
        [[CHECK, FORMAT, "true"]],
        [[f"{CHECK}/scripts", FORMAT]],
        [[CHECK, f"{FORMAT}/scripts"]],
        [[CHECK.replace("--no-project ", ""), FORMAT]],
        [[CHECK]],
        [[FORMAT]],
        [[f"# {CHECK}", FORMAT]],
        [[CHECK], [FORMAT]],
        [[CHECK, FORMAT], [f"{CHECK} || true"]],
        [["prov"]],
    ],
    ids=[
        "check-eller-true",
        "format-eller-true",
        "check-semikolon-true",
        "format-semikolon-true",
        "check-ror",
        "format-ror",
        "exit-zero",
        "set-plus-e",
        "extra-rad-sist",
        "check-smalare-sokvag",
        "format-smalare-sokvag",
        "utan-no-project",
        "utan-format",
        "utan-check",
        "bortkommenterad-check",
        "raderna-i-var-sitt-steg",
        "ruff-i-ett-steg-till",
        "utan-ruffsteg",
    ],
)
def test_radprovet_faller_andra_rader_an_beslutets(tmp_path: Path, stegen: list[list[str]]) -> None:
    """Varje annan rad i ruffsteget än beslutets två fälls (R1 punkt 5, issue #35)."""
    _skriv_filer(tmp_path, {CI: _ci_med_rader(stegen)})
    assert ruffstegens_rader(tmp_path) != [RUFFRADERNA]


def test_radprovet_faller_ruffsteget_i_ett_annat_jobb(tmp_path: Path) -> None:
    _skriv_filer(tmp_path, {CI: _ci_med_rader([[CHECK, FORMAT]], jobbet="annat")})
    assert ruffstegens_rader(tmp_path) == []


# --- Den enda ruffkonfigurationen -------------------------------------------------------------


def _repots_filer(rot: Path = ROT) -> list[Path]:
    """Filerna i git och de nya som inte är ignorerade."""
    kommando = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    utdata = subprocess.run(kommando, cwd=rot, capture_output=True, text=True, check=True).stdout
    return [Path(fil) for fil in utdata.split("\0") if fil and (rot / fil).is_file()]


def _har_ruffinstallningar(fil: Path, rot: Path = ROT) -> bool:
    if fil.name in {"ruff.toml", ".ruff.toml"}:
        return fil != RUFF_TOML
    if fil.name != "pyproject.toml":
        return False
    return "ruff" in tomllib.loads((rot / fil).read_text(encoding="utf-8")).get("tool", {})


def _andra_ruffkonfigurationer(rot: Path = ROT) -> list[str]:
    """Filerna med ruffinställningar utöver ruff.toml i roten."""
    return [str(fil) for fil in _repots_filer(rot) if _har_ruffinstallningar(fil, rot)]


def test_ruff_toml_i_roten_ar_den_enda_ruffkonfigurationen() -> None:
    assert _andra_ruffkonfigurationer() == []


@pytest.mark.parametrize(
    ("filen", "texten", "faller"),
    [
        (".ruff.toml", "line-length = 100\n", True),
        ("tests/ruff.toml", "line-length = 100\n", True),
        ("tests/.ruff.toml", "line-length = 100\n", True),
        ("pyproject.toml", "[tool.ruff]\nline-length = 100\n", True),
        ("tests/pyproject.toml", "[tool.ruff]\nline-length = 100\n", True),
        ("pyproject.toml", '[project]\nname = "exempel"\n', False),
        ("ruff.toml", "line-length = 100\n", False),
    ],
    ids=[
        "dold-ruff-toml-i-roten",
        "ruff-toml-i-underkatalog",
        "dold-ruff-toml-i-underkatalog",
        "pyproject-med-tool-ruff",
        "pyproject-i-underkatalog-med-tool-ruff",
        "pyproject-utan-tool-ruff",
        "ruff-toml-i-roten",
    ],
)
def test_konfigurationsprovet_faller_en_annan_ruffkonfiguration(
    tmp_path: Path, filen: str, texten: str, faller: bool
) -> None:
    """Ett temporärt git-repo med en påhittad konfigurationsfil, som inte är committad."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    _skriv_filer(tmp_path, {Path(filen): texten})
    assert _andra_ruffkonfigurationer(tmp_path) == ([filen] if faller else [])
