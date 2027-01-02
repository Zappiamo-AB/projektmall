"""Stegen i `ci.yml` som hoppar över `make check` för en dokumentändring (beslut R8 punkt 8, #85).

Proven läser jobbet *Projektets kontroller* och räknar ut stegens villkor för varje svar som
beslutssteget kan ge, också inget svar alls. Ett av `make check` och `make check-dok` ska alltid
köras. Stegen som hämtar måtten och räknar om kravmatrisens mått körs också på riktigt, i ett
litet projekt med ett låtsas-`gh`.

Villkoren får jämföra `steps.andring.outputs.*` och `github.event_name` med text, använda `&&`,
`||`, `!` och parenteser, och anropa statusfunktionerna och `hashFiles`.
"""

import glob
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, NamedTuple

import pytest
import yaml
from grindprojekt import adapter_som_misslyckas, adapter_som_skriver, installningen, skriv

ROT = Path(__file__).resolve().parents[2]
CI = ROT / ".github" / "workflows" / "ci.yml"

SVAREN = ["ja", "nej", ""]
KORNINGEN = "steps.andring.outputs.korning"

Steg = dict[str, Any]


# --- Jobbet och stegen ------------------------------------------------------------------


def _jobbet() -> dict[str, Any]:
    jobbet: dict[str, Any] = yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]["projekt"]
    return jobbet


def _stegen() -> list[Steg]:
    stegen: list[Steg] = _jobbet()["steps"]
    return stegen


def _steget(nyckel: str, vardet: str) -> Steg:
    traffar = [steg for steg in _stegen() if steg.get(nyckel) == vardet]
    assert len(traffar) == 1, f"jobbet har {len(traffar)} steg med {nyckel}: {vardet}"
    return traffar[0]


def _platsen(steget: Steg) -> int:
    return _stegen().index(steget)


def _med_texten(texten: str) -> list[Steg]:
    """Stegen som har texten någonstans: i villkoret, kommandona, miljön eller indata."""
    return [steg for steg in _stegen() if texten in str(steg)]


# --- Villkoren --------------------------------------------------------------------------

# Delarna i ett villkor och hur de skrivs i Python. Ordningen är den som de prövas i.
DELARNA = [
    (r"'[^']*'", lambda delen: repr(delen[1:-1])),
    (r"&&", lambda _: " and "),
    (r"\|\|", lambda _: " or "),
    (r"[!=]=", lambda delen: delen),
    (r"!", lambda _: " not "),
    (r"[(),]|\s+", lambda delen: delen),
    (r"[A-Za-z_][\w.-]*", lambda delen: f"varden[{delen!r}]"),
]
MONSTRET = re.compile("|".join(f"({monster})" for monster, _ in DELARNA))


def _som_python(villkoret: str) -> str:
    delarna = list(MONSTRET.finditer(villkoret))
    assert "".join(delen[0] for delen in delarna) == villkoret, f"okänt villkor: {villkoret}"
    return "".join(DELARNA[(delen.lastindex or 1) - 1][1](delen[0]) for delen in delarna).strip()


def _hash_files(katalogen: Path | None, monstren: tuple[str, ...]) -> str:
    """Som `hashFiles`: tom text när ingen fil i katalogen matchar."""
    if katalogen is None:
        return ""
    traffar = [t for m in monstren for t in glob.glob(m, root_dir=katalogen, recursive=True)]
    return "abc" if any((katalogen / traff).is_file() for traff in traffar) else ""


def _kors(
    steget: Steg, dokument: str, katalogen: Path | None = None, misslyckat: bool = False
) -> bool:
    """Om steget körs när beslutssteget svarade så, med filerna i katalogen. `misslyckat` säger
    om ett tidigare steg har misslyckats."""
    villkoret = str(steget.get("if", "success()")).strip()
    villkoret = villkoret.removeprefix("${{").removesuffix("}}").strip()
    varden = {
        "steps.andring.outputs.dokument": dokument,
        "steps.andring.outputs.gron": "a" * 40 if dokument == "ja" else "",
        KORNINGEN: "9000" if dokument == "ja" else "",
        "github.event_name": "pull_request",
        "success": lambda: not misslyckat,
        "always": lambda: True,
        "failure": lambda: misslyckat,
        "cancelled": lambda: False,
        "hashFiles": lambda *monstren: _hash_files(katalogen, monstren),
    }
    return bool(eval(_som_python(villkoret), {"__builtins__": {}}, {"varden": varden}))


@pytest.mark.parametrize(
    ("villkoret", "vantat"),
    [
        ("steps.andring.outputs.dokument == 'ja'", [True, False, False]),
        ("${{ steps.andring.outputs.dokument != 'ja' }}", [False, True, True]),
        ("steps.andring.outputs.dokument == 'nej'", [False, True, False]),
        ("!cancelled() && steps.andring.outputs.dokument != 'ja'", [False, True, True]),
        ("${{ !(failure() || steps.andring.outputs.dokument == '') }}", [True, True, False]),
    ],
)
def test_villkorsprovet_raknar_ut_villkoren(villkoret: str, vantat: list[bool]) -> None:
    """Motprov: det tredje villkoret hoppar över steget när beslutssteget inte svarade."""
    assert [_kors({"if": villkoret}, svaret) for svaret in SVAREN] == vantat


# --- make check och make check-dok ------------------------------------------------------


@pytest.mark.parametrize(
    ("dokument", "vantat"),
    [("ja", "make check-dok"), ("nej", "make check"), ("", "make check")],
    ids=["ja", "nej", "inget_svar"],
)
def test_precis_ett_av_kontrollstegen_kors(dokument: str, vantat: str) -> None:
    namnen = ["make check", "make check-dok"]
    assert [n for n in namnen if _kors(_steget("name", n), dokument)] == [vantat]


@pytest.mark.parametrize("malet", ["check", "check-dok"])
def test_kontrollstegen_kor_sitt_mal_och_doljer_inget_fel(malet: str) -> None:
    steget = _steget("name", f"make {malet}")
    assert re.search(rf"^\s*make {malet}\s*$", steget["run"], re.MULTILINE), steget["run"]
    assert "continue-on-error" not in steget


def test_jobbet_behaller_sitt_namn_och_hoppas_aldrig_over() -> None:
    jobbet = _jobbet()
    assert jobbet["name"] == "Projektets kontroller"
    assert not {"if", "needs", "continue-on-error"} & set(jobbet)


# --- Beslutssteget ----------------------------------------------------------------------


def test_beslutet_fattas_i_ett_steg_fore_kontrollerna() -> None:
    beslutet = _steget("id", "andring")
    assert "python3 scripts/dokumentandring.py" in beslutet["run"]
    kontrollerna = [_steget("name", "make check"), _steget("name", "make check-dok")]
    assert all(_platsen(beslutet) < _platsen(steget) for steget in kontrollerna)


def test_beslutssteget_far_prens_commits_och_token() -> None:
    miljon = _steget("id", "andring")["env"]
    assert miljon["BAS_SHA"] == "${{ github.event.pull_request.base.sha }}"
    assert miljon["HEAD_SHA"] == "${{ github.event.pull_request.head.sha }}"
    assert miljon["HEAD_GREN"] in (
        "${{ github.head_ref }}",
        "${{ github.event.pull_request.head.ref }}",
    )
    assert miljon["GH_TOKEN"] in ("${{ github.token }}", "${{ secrets.GITHUB_TOKEN }}")


def test_grenens_namn_skrivs_inte_in_i_kommandona() -> None:
    """Den som öppnar PR:en väljer grenens namn, så i `run` kan det bli ett eget kommando."""
    kommandona = "\n".join(str(steg.get("run", "")) for steg in _stegen())
    assert not re.search(r"\$\{\{[^}]*head[._]ref", kommandona)


# --- Måtten från den gröna körningen ----------------------------------------------------

INSAMLINGEN = "scripts/matt_insamling.py"
HAMTADE = "matt-gron/matt.json"

LATSAS_GH = """\
#!/bin/sh
# `gh run download <id> --name matt --dir <katalog>`, som misslyckas utan ARTEFAKTEN.
[ "$1 $2" = "run download" ] && [ -n "$ARTEFAKTEN" ] || exit 1
katalogen=.
while [ $# -gt 0 ]; do
  case "$1" in
    --dir=*) katalogen=${1#--dir=} ;;
    --dir | -D) katalogen=$2 ;;
  esac
  shift
done
mkdir -p "$katalogen" && printf '%s' "$ARTEFAKTEN" > "$katalogen/matt.json"
"""

SPECEN = """### User Story 1 - Boka (Priority: P1)

**Acceptance Scenarios**:

1. **Given** en besökare, **When** hen bokar, **Then** kommer ett mejl.
"""

GRONA_MATT = {
    "tackning": 81.5,
    "tackning_alla": 90.0,
    "scenarier_med_test": 7,
    "luckor": 8,
    "avvikelser": 9,
    "cykler": 1,
    "beroenden": 4,
    "par": 2,
    "dubbletter": 3,
}
# Kravmatrisens mått i projektet nedan: ett scenario och inga tester.
OMRAKNADE_MATT = {**GRONA_MATT, "scenarier_med_test": 0, "luckor": 1, "avvikelser": 0}


class Utfallet(NamedTuple):
    """Stegens utskrift, om något av dem fällde jobbet och filen som laddas upp som `matt`."""

    utskriften: str
    misslyckat: bool
    sparat: str | None


def _skriv_korbar(rot: Path, sokvagen: str, text: str) -> None:
    skriv(rot, sokvagen, text).chmod(0o755)


def _projektet(rot: Path) -> Path:
    """Ett projekt med kravmatris, mallens skript och ett låtsas-`gh` först i PATH."""
    skriv(rot, "Makefile", "check:\n\ttrue\ncheck-dok:\n\ttrue\n")
    skriv(rot, "specs/001-boka/spec.md", SPECEN)
    adaptern = adapter_som_skriver(rot, "tester", {"tester": [], "fel": []})
    installningen(rot, kravmatris={"tester": adaptern})
    # En kopia, eftersom skripten räknar ut förvald rot ur sin egen sökväg.
    shutil.copytree(ROT / "scripts", rot / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    _skriv_korbar(rot, "bin/gh", LATSAS_GH)
    _skriv_korbar(rot, "bin/python3", f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    return rot


def _uppladdningen() -> Steg:
    [uppladdningen] = _med_texten("actions/upload-artifact@")
    return uppladdningen


def _mattens_steg() -> list[Steg]:
    """Stegen före uppladdningen som kan hämta måtten, räkna om eller flytta dem, eller säga att
    de saknas."""
    texterna = (KORNINGEN, INSAMLINGEN, "matt.json", "::notice::")
    fore = _stegen()[: _platsen(_uppladdningen())]
    stegen = [steg for steg in fore if any(texten in str(steg) for texten in texterna)]
    return [steg for steg in stegen if steg.get("name") != "make check-dok"]


def _kor_en_action(steget: Steg, katalogen: Path, artefakten: str) -> tuple[str, bool]:
    """En action hämtar artefakten till `path` eller misslyckas."""
    assert "download-artifact" in steget["uses"]
    if artefakten:
        skriv(katalogen, f"{steget['with'].get('path', '.')}/matt.json", artefakten)
    return "", bool(artefakten)


def _kor_steget(steget: Steg, katalogen: Path, artefakten: str) -> tuple[str, bool]:
    """Stegets utskrift och om det lyckades. En tom artefakt är en som saknas."""
    if "uses" in steget:
        return _kor_en_action(steget, katalogen, artefakten)
    miljon = {
        "PATH": f"{katalogen / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "ARTEFAKTEN": artefakten,
        "GITHUB_REPOSITORY": "Exempel/projektet",
        "GITHUB_STEP_SUMMARY": str(katalogen / "sammanfattningen"),
        **{namnet: "9000" for namnet in steget.get("env", {})},
    }
    svaret = subprocess.run(
        ("bash", "-e", "-c", steget["run"]),
        cwd=katalogen,
        env=miljon,
        capture_output=True,
        text=True,
        check=False,
    )
    return svaret.stdout + svaret.stderr, svaret.returncode == 0


def _det_sparade(katalogen: Path, misslyckat: bool) -> str | None:
    """Filen som laddas upp som artefakten `matt`, eller None när inget laddas upp."""
    uppladdningen = _uppladdningen()
    filen = katalogen / uppladdningen["with"]["path"]
    laddas_upp = _kors(uppladdningen, "ja", katalogen, misslyckat) and filen.is_file()
    return filen.read_text(encoding="utf-8") if laddas_upp else None


def _kor_en_dokumentandring(katalogen: Path, artefakten: str) -> Utfallet:
    """Kör måttens steg i ordning, som jobbet gör när beslutssteget svarade ja."""
    utskriften, misslyckat = "", False
    for steget in _mattens_steg():
        if _kors(steget, "ja", katalogen, misslyckat):
            texten, lyckades = _kor_steget(steget, katalogen, artefakten)
            utskriften += texten
            misslyckat |= not (lyckades or steget.get("continue-on-error") is True)
    return Utfallet(utskriften, misslyckat, _det_sparade(katalogen, misslyckat))


MED_GH = {
    "env": {"KORNING": "${{ steps.andring.outputs.korning }}"},
    "run": 'gh run download "$KORNING" --name matt --dir matt-gron || echo "::notice::Saknas"\n',
}
MED_EN_ACTION = {
    "uses": "actions/download-artifact@v0",
    "continue-on-error": True,
    "with": {"name": "matt", "path": "matt-gron"},
}


@pytest.mark.parametrize("artefakten", ["{}", ""], ids=["finns", "saknas"])
@pytest.mark.parametrize("steget", [MED_GH, MED_EN_ACTION], ids=["gh", "action"])
def test_hamtningsprovet_godtar_bada_satten(tmp_path: Path, steget: Steg, artefakten: str) -> None:
    """Motprov: måtten får hämtas med `gh run download` eller med en action."""
    _kor_steget(steget, _projektet(tmp_path), artefakten)
    assert (tmp_path / HAMTADE).exists() == bool(artefakten)


def test_matten_hamtas_bara_vid_en_dokumentandring() -> None:
    hamtar = _med_texten(KORNINGEN)
    assert hamtar, "inget steg använder den gröna körningen"
    assert all("matt" in str(steg) for steg in hamtar)
    for steget in hamtar:
        assert [_kors(steget, svaret) for svaret in SVAREN] == [True, False, False]


def _insamlingarna(med_fran: bool) -> list[Steg]:
    """Stegen som kör insamlingen med `--fran` och den hämtade filen, eller utan `--fran`."""
    flaggan = rf"\s+--fran[ =]{re.escape(HAMTADE)}(\s|$)" if med_fran else r"(?!.*--fran)"
    monstret = re.compile(rf"python3 {re.escape(INSAMLINGEN)}{flaggan}")
    return [steg for steg in _stegen() if monstret.search(str(steg.get("run", "")))]


@pytest.mark.parametrize(
    ("med_fran", "vantat"),
    [(False, [False, True, True]), (True, [True, False, False])],
    ids=["alla_matt", "bara_kravmatrisens"],
)
def test_insamlingen_kors_med_fran_bara_vid_en_dokumentandring(
    tmp_path: Path, med_fran: bool, vantat: list[bool]
) -> None:
    skriv(tmp_path, HAMTADE, "{}")
    stegen = _insamlingarna(med_fran)
    assert [[_kors(steg, svaret, tmp_path) for svaret in SVAREN] for steg in stegen] == [vantat]


@pytest.mark.parametrize("dokument", SVAREN)
def test_matten_sparas_pa_nytt_efter_hamtningen(tmp_path: Path, dokument: str) -> None:
    uppladdningen = _uppladdningen()
    assert uppladdningen["with"]["name"] == "matt"
    skriv(tmp_path, uppladdningen["with"]["path"], "{}")
    assert _kors(uppladdningen, dokument, tmp_path)
    hamtar = _med_texten(KORNINGEN)
    assert hamtar and all(_platsen(steg) < _platsen(uppladdningen) for steg in hamtar)


def test_de_hamtade_matten_sparas_med_kravmatrisens_matt_omraknade(tmp_path: Path) -> None:
    utfallet = _kor_en_dokumentandring(_projektet(tmp_path), json.dumps(GRONA_MATT))
    assert not utfallet.misslyckat, utfallet.utskriften
    assert utfallet.sparat is not None, utfallet.utskriften
    assert json.loads(utfallet.sparat) == OMRAKNADE_MATT


def test_saknade_matt_ger_en_notis_och_inget_fel(tmp_path: Path) -> None:
    utfallet = _kor_en_dokumentandring(_projektet(tmp_path), "")
    assert "::notice::" in utfallet.utskriften
    assert not utfallet.misslyckat, utfallet.utskriften
    assert utfallet.sparat is None


def test_inga_matt_sparas_nar_den_hamtade_filen_inte_gar_att_lasa(tmp_path: Path) -> None:
    assert _kor_en_dokumentandring(_projektet(tmp_path), "{trasig").sparat is None


def test_de_gamla_matten_sparas_inte_nar_omrakningen_misslyckas(tmp_path: Path) -> None:
    rot = _projektet(tmp_path)
    installningen(rot, kravmatris={"tester": adapter_som_misslyckas(rot, "tester")})
    assert _kor_en_dokumentandring(rot, json.dumps(GRONA_MATT)).sparat is None
