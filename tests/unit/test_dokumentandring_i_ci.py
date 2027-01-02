"""Stegen i `ci.yml` som hoppar över `make check` för en dokumentändring (beslut R8 punkt 8, #85).

Proven läser jobbet *Projektets kontroller* och räknar ut stegens villkor för varje svar som
beslutssteget kan ge, också inget svar alls. Ett av `make check` och `make check-dok` ska alltid
köras. Stegen som hämtar måtten körs också på riktigt, i en tom katalog med ett låtsas-`gh`.

Villkoren får jämföra `steps.andring.outputs.*` och `github.event_name` med text, använda `&&`,
`||`, `!` och parenteser, och anropa statusfunktionerna och `hashFiles`.
"""

import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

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


def _kors(steget: Steg, dokument: str, matten_finns: bool = False) -> bool:
    """Om steget körs när beslutssteget svarade så och inget steg har misslyckats."""
    villkoret = str(steget.get("if", "success()")).strip()
    villkoret = villkoret.removeprefix("${{").removesuffix("}}").strip()
    varden = {
        "steps.andring.outputs.dokument": dokument,
        "steps.andring.outputs.gron": "a" * 40 if dokument == "ja" else "",
        KORNINGEN: "9000" if dokument == "ja" else "",
        "github.event_name": "pull_request",
        "success": lambda: True,
        "always": lambda: True,
        "failure": lambda: False,
        "cancelled": lambda: False,
        "hashFiles": lambda *_: "abc" if matten_finns else "",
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

LATSAS_GH = """\
#!/bin/sh
# `gh run download <id> --name matt --dir <katalog>`, som misslyckas utan MATTEN_FINNS.
[ "$1 $2" = "run download" ] && [ -n "$MATTEN_FINNS" ] || exit 1
katalogen=.
while [ $# -gt 0 ]; do
  case "$1" in
    --dir=*) katalogen=${1#--dir=} ;;
    --dir | -D) katalogen=$2 ;;
  esac
  shift
done
mkdir -p "$katalogen" && echo '{}' > "$katalogen/matt.json"
"""


def _hamtningen() -> list[Steg]:
    """Stegen som bara körs vid en dokumentändring, utom `make check-dok`: de hämtar måtten från
    den gröna körningen eller säger att de saknas."""
    stegen = [steg for steg in _stegen() if KORNINGEN in str(steg) or "::notice::" in str(steg)]
    utan_dok = [steg for steg in stegen if steg.get("name") != "make check-dok"]
    return [steg for steg in utan_dok if _kors(steg, "ja") and not _kors(steg, "nej")]


def _kor_steget(steget: Steg, katalogen: Path, matten_finns: bool) -> str:
    """Stegets utskrift. En action hämtar artefakten till `path` eller misslyckas."""
    if "uses" in steget:
        assert "download-artifact" in steget["uses"]
        assert matten_finns or steget.get("continue-on-error") is True
        malet = katalogen / steget["with"].get("path", ".")
        if matten_finns:
            malet.mkdir(exist_ok=True)
            (malet / "matt.json").write_text("{}\n", encoding="utf-8")
        return ""
    miljon = {
        "PATH": f"{katalogen / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "MATTEN_FINNS": "ja" if matten_finns else "",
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
    assert svaret.returncode == 0, svaret.stdout + svaret.stderr
    return svaret.stdout


MED_GH = {
    "env": {"KORNING": "${{ steps.andring.outputs.korning }}"},
    "run": 'gh run download "$KORNING" --name matt --dir . || echo "::notice::Måtten saknas"\n',
}
MED_EN_ACTION = {
    "uses": "actions/download-artifact@v0",
    "continue-on-error": True,
    "with": {"name": "matt"},
}


@pytest.mark.parametrize("matten_finns", [True, False])
@pytest.mark.parametrize("steget", [MED_GH, MED_EN_ACTION], ids=["gh", "action"])
def test_hamtningsprovet_godtar_bada_satten(
    tmp_path: Path, steget: Steg, matten_finns: bool
) -> None:
    """Motprov: måtten får hämtas med `gh run download` eller med en action."""
    _skriv_gh(tmp_path)
    _kor_steget(steget, tmp_path, matten_finns)
    assert (tmp_path / "matt.json").exists() == matten_finns


def _skriv_gh(katalogen: Path) -> None:
    gh = katalogen / "bin" / "gh"
    gh.parent.mkdir()
    gh.write_text(LATSAS_GH, encoding="utf-8")
    gh.chmod(0o755)


def _kor_hamtningen(katalogen: Path, matten_finns: bool) -> str:
    _skriv_gh(katalogen)
    utskriften = ""
    for steget in _hamtningen():
        if _kors(steget, "ja", (katalogen / "matt.json").exists()):
            utskriften += _kor_steget(steget, katalogen, matten_finns)
    return utskriften


def test_matten_hamtas_bara_vid_en_dokumentandring() -> None:
    hamtar = _med_texten(KORNINGEN)
    assert hamtar, "inget steg använder den gröna körningen"
    assert all("matt" in str(steg) for steg in hamtar)
    for steget in hamtar:
        assert [_kors(steget, svaret) for svaret in SVAREN] == [True, False, False]


def test_matten_raknas_bara_nar_hela_kontrollen_kors() -> None:
    [steget] = _med_texten("scripts/matt_insamling.py")
    assert [_kors(steget, svaret) for svaret in SVAREN] == [False, True, True]


@pytest.mark.parametrize("dokument", SVAREN)
def test_matten_sparas_pa_nytt_efter_hamtningen(dokument: str) -> None:
    [uppladdningen] = _med_texten("actions/upload-artifact@")
    assert uppladdningen["with"]["name"] == "matt"
    assert _kors(uppladdningen, dokument, matten_finns=True)
    hamtar = _med_texten(KORNINGEN)
    assert hamtar and all(_platsen(steg) < _platsen(uppladdningen) for steg in hamtar)


def test_de_hamtade_matten_ligger_dar_uppladdningen_laser_dem(tmp_path: Path) -> None:
    _kor_hamtningen(tmp_path, matten_finns=True)
    [uppladdningen] = _med_texten("actions/upload-artifact@")
    assert (tmp_path / uppladdningen["with"]["path"]).is_file()


def test_saknade_matt_ger_en_notis_och_inget_fel(tmp_path: Path) -> None:
    assert "::notice::" in _kor_hamtningen(tmp_path, matten_finns=False)
    assert not (tmp_path / "matt.json").exists()
