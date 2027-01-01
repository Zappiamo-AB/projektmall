"""Utcheckningarna i arbetsflödena sparar inte jobbets inloggning (issue #59).

`actions/checkout` sparar annars jobbets token, eller nyckeln i `ssh-key`, på disken, där alla
senare steg i jobbet kommer åt den. Från v6 sparas token i en egen fil i `$RUNNER_TEMP`, som
git-inställningarna hänvisar till. Varje utcheckning har därför `persist-credentials: false`,
utom de i `UNDANTAGEN`. Ett undantag gäller en utcheckning i ett jobb som kör `git push`, och
det ska tas bort när det inte behövs längre.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
import yaml

ARBETSFLODENA = Path(__file__).resolve().parents[2] / ".github" / "workflows"
UTCHECKNINGEN = "actions/checkout@"
# En rad som är bortkommenterad i skalet räknas inte.
PUSHEN = re.compile(r"^[^#\n]*\bgit push\b", re.MULTILINE)


@dataclass(frozen=True)
class Undantag:
    """En utcheckning som får spara inloggningen, och skälet till det."""

    fil: str
    jobb: str
    skal: str

    @property
    def platsen(self) -> tuple[str, str]:
        return self.fil, self.jobb


UNDANTAGEN = (
    Undantag(
        fil="bocka-av.yml",
        jobb="bocka-av",
        skal="Jobbet pushar avbockningen till main med deploy-nyckeln, som utcheckningen sparar.",
    ),
)


# --- Kontrollen -----------------------------------------------------------------------


@dataclass(frozen=True)
class Jobb:
    fil: str
    namn: str
    stegen: list[dict[str, Any]]

    @property
    def platsen(self) -> tuple[str, str]:
        return self.fil, self.namn

    @property
    def pushar(self) -> bool:
        return any(PUSHEN.search(str(steget.get("run", ""))) for steget in self.stegen)

    def sparande_utcheckningar(self) -> list[dict[str, Any]]:
        return [steget for steget in self.stegen if _sparar_inloggningen(steget)]


def _sparar_inloggningen(steget: dict[str, Any]) -> bool:
    if not str(steget.get("uses", "")).lower().startswith(UTCHECKNINGEN):
        return False
    return (steget.get("with") or {}).get("persist-credentials") is not False


def _jobben(katalog: Path) -> Iterator[Jobb]:
    """Jobben i alla arbetsflöden. GitHub läser både `.yml` och `.yaml`."""
    for fil in sorted(katalog.glob("*.y*ml")):
        flodet = yaml.safe_load(fil.read_text(encoding="utf-8"))
        for namn, jobbet in flodet["jobs"].items():
            yield Jobb(fil.name, namn, jobbet.get("steps", []))


def _undantagets_fel(undantaget: Undantag, jobben: list[Jobb]) -> list[str]:
    jobbet = next((jobb for jobb in jobben if jobb.platsen == undantaget.platsen), None)
    kraven = {
        "saknar skäl": bool(undantaget.skal.strip()),
        "behövs inte: ingen utcheckning sparar inloggningen": (
            jobbet is not None and bool(jobbet.sparande_utcheckningar())
        ),
        "behövs inte: jobbet kör inte git push": jobbet is None or jobbet.pushar,
    }
    platsen = f"undantaget för {undantaget.fil}, jobbet {undantaget.jobb}"
    return [f"{platsen} {felet}" for felet, uppfyllt in kraven.items() if not uppfyllt]


def _jobbets_fel(jobbet: Jobb, undantagen: tuple[Undantag, ...]) -> list[str]:
    """Ett undantag gäller en utcheckning, så en till i samma jobb är ett fel."""
    antal_undantag = sum(undantaget.platsen == jobbet.platsen for undantaget in undantagen)
    return [
        f"{jobbet.fil}, jobbet {jobbet.namn}: utcheckningen saknar persist-credentials: false"
        for _ in jobbet.sparande_utcheckningar()[antal_undantag:]
    ]


def _felen(katalog: Path, undantagen: tuple[Undantag, ...]) -> list[str]:
    jobben = list(_jobben(katalog))
    i_jobben = [felet for jobbet in jobben for felet in _jobbets_fel(jobbet, undantagen)]
    i_undantagen = [felet for ett in undantagen for felet in _undantagets_fel(ett, jobben)]
    return i_jobben + i_undantagen


def test_utcheckningarna_i_arbetsflodena_sparar_inte_inloggningen() -> None:
    assert _felen(ARBETSFLODENA, UNDANTAGEN) == []


# --- Kontrollen mot påhittade arbetsflöden --------------------------------------------

SPARAR = {"uses": "actions/checkout@v4"}
SPARAR_INTE = {"uses": "actions/checkout@v4", "with": {"persist-credentials": False}}
PUSHAR = {"run": "git commit -am prov\ngit push origin HEAD:main"}
PUSHAR_INTE = {"run": "make check\n# git push origin HEAD:main"}
UNDANTAGET = Undantag(fil="prov.yml", jobb="prov", skal="Jobbet pushar.")

SAKNAR_FALSE = "jobbet prov: utcheckningen saknar persist-credentials: false"
SAKNAR_SKAL = "saknar skäl"
INGEN_UTCHECKNING = "behövs inte: ingen utcheckning sparar inloggningen"
INGEN_PUSH = "behövs inte: jobbet kör inte git push"


def _skriv_flodet(katalog: Path, stegen: list[dict[str, Any]], fil: str = "prov.yml") -> None:
    flodet = {"name": "Prov", "jobs": {"prov": {"runs-on": "ubuntu-latest", "steps": stegen}}}
    (katalog / fil).write_text(yaml.safe_dump(flodet), encoding="utf-8")


@pytest.mark.parametrize("fil", ["prov.yml", "prov.yaml"])
@pytest.mark.parametrize(
    "installningarna",
    [None, {"ref": "main"}, {"persist-credentials": True}],
    ids=["utan_with", "utan_installningen", "true"],
)
def test_en_utcheckning_utan_false_ar_ett_fel(
    tmp_path: Path, installningarna: dict[str, Any] | None, fil: str
) -> None:
    _skriv_flodet(tmp_path, [SPARAR | {"with": installningarna}], fil)
    assert _felen(tmp_path, ()) == [f"{fil}, {SAKNAR_FALSE}"]


def test_en_utcheckning_med_false_ar_ratt(tmp_path: Path) -> None:
    _skriv_flodet(tmp_path, [SPARAR_INTE, PUSHAR_INTE])
    assert _felen(tmp_path, ()) == []


def test_en_undantagen_utcheckning_i_ett_jobb_som_pushar_ar_ratt(tmp_path: Path) -> None:
    _skriv_flodet(tmp_path, [SPARAR, PUSHAR])
    assert _felen(tmp_path, (UNDANTAGET,)) == []


def test_undantaget_galler_inte_en_till_utcheckning_i_jobbet(tmp_path: Path) -> None:
    _skriv_flodet(tmp_path, [SPARAR, SPARAR, PUSHAR])
    assert _felen(tmp_path, (UNDANTAGET,)) == [f"prov.yml, {SAKNAR_FALSE}"]


@pytest.mark.parametrize(
    ("stegen", "undantaget", "felet"),
    [
        ([SPARAR, PUSHAR], replace(UNDANTAGET, skal=" "), SAKNAR_SKAL),
        ([SPARAR_INTE, PUSHAR], UNDANTAGET, INGEN_UTCHECKNING),
        ([PUSHAR], UNDANTAGET, INGEN_UTCHECKNING),
        ([SPARAR, PUSHAR_INTE], UNDANTAGET, INGEN_PUSH),
    ],
    ids=["utan_skal", "har_redan_false", "utan_utcheckning", "utan_push"],
)
def test_ett_undantag_som_inte_haller_ar_ett_fel(
    tmp_path: Path, stegen: list[dict[str, Any]], undantaget: Undantag, felet: str
) -> None:
    _skriv_flodet(tmp_path, stegen)
    assert _felen(tmp_path, (undantaget,)) == [
        f"undantaget för prov.yml, jobbet prov {felet}",
    ]


@pytest.mark.parametrize(
    "undantaget",
    [replace(UNDANTAGET, fil="borttaget.yml"), replace(UNDANTAGET, jobb="borttaget")],
    ids=["flodet_finns_inte", "jobbet_finns_inte"],
)
def test_ett_undantag_for_nagot_som_inte_finns_ar_ett_fel(
    tmp_path: Path, undantaget: Undantag
) -> None:
    _skriv_flodet(tmp_path, [SPARAR_INTE, PUSHAR])
    [felet] = _felen(tmp_path, (undantaget,))
    assert felet.endswith(INGEN_UTCHECKNING)
