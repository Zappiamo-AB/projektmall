"""Arbetsflödet *Kontrollera main* (beslut R5 punkt 6, issue #58).

Kontrollen i `_felen` prövas mot arbetsflödet som det är, och mot kopior av det där en ändring
ger skrivrätt eller gör att en otillåten commit inte ger rött.
"""

import ast
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

ROT = Path(__file__).resolve().parents[2]
FLODET = ROT / ".github" / "workflows" / "kontrollera-main.yml"
SKRIPTET = ROT / "scripts" / "kontrollera_main.py"

KOMMANDOT = "python3 -I scripts/kontrollera_main.py"
LASRATTEN = {"contents": "read", "pull-requests": "read"}
MILJON = {
    "GH_TOKEN": "${{ github.token }}",
    "KONTROLLERA_MAIN_FRAN": "${{ vars.KONTROLLERA_MAIN_FRAN }}",
}
EN_GANG_PER_DYGN = re.compile(r"\d{1,2} \d{1,2} \* \* \*")
# PyYAML läser nyckeln `on` som sant.
STARTAS_AV = True

Flodet = dict[Any, Any]


# --- Kontrollen -----------------------------------------------------------------------


def _jobben(flodet: Flodet) -> list[dict[str, Any]]:
    return list(flodet["jobs"].values())


def _stegen(flodet: Flodet) -> list[dict[str, Any]]:
    return [steget for jobbet in _jobben(flodet) for steget in jobbet["steps"]]


def _kors_efter_varje_push_till_main(flodet: Flodet) -> bool:
    """Ett filter på filer skulle hoppa över en del av pusharna."""
    return flodet[STARTAS_AV].get("push") == {"branches": ["main"]}


def _kors_en_gang_per_dygn(flodet: Flodet) -> bool:
    tiderna = [tiden["cron"] for tiden in flodet[STARTAS_AV].get("schedule", [])]
    return len(tiderna) == 1 and EN_GANG_PER_DYGN.fullmatch(tiderna[0]) is not None


def _har_bara_lasratt(flodet: Flodet) -> bool:
    """Jobbets egna rättigheter ersätter arbetsflödets."""
    alla = flodet.get("permissions")
    return all(jobbet.get("permissions", alla) == LASRATTEN for jobbet in _jobben(flodet))


def _delarna(flodet: Flodet) -> list[dict[Any, Any]]:
    return [flodet, *_jobben(flodet), *_stegen(flodet)]


def _saknar(nyckeln: str) -> Callable[[Flodet], bool]:
    """Nyckeln finns varken i flödet, i något jobb eller i något steg."""
    return lambda flodet: all(nyckeln not in delen for delen in _delarna(flodet))


def _kor_bara_skriptet(flodet: Flodet) -> bool:
    """Inget annat kommando kan dölja utfallet."""
    return [steget["run"].strip() for steget in _stegen(flodet) if "run" in steget] == [KOMMANDOT]


def _miljoerna(flodet: Flodet) -> list[dict[str, str]]:
    """Miljön i varje steg med ett kommando."""
    return [
        flodet.get("env", {}) | jobbet.get("env", {}) | steget.get("env", {})
        for jobbet in _jobben(flodet)
        for steget in jobbet["steps"]
        if "run" in steget
    ]


def _ger_skriptet_miljon(flodet: Flodet) -> bool:
    return all(MILJON.items() <= miljon.items() for miljon in _miljoerna(flodet))


def _hamtar_hela_historiken(flodet: Flodet) -> bool:
    djupen = [
        steget.get("with", {}).get("fetch-depth")
        for steget in _stegen(flodet)
        if str(steget.get("uses", "")).startswith("actions/checkout@")
    ]
    return djupen == [0]


KRAVEN: dict[str, Callable[[Flodet], bool]] = {
    "körs inte efter varje push till main": _kors_efter_varje_push_till_main,
    "körs inte en gång per dygn": _kors_en_gang_per_dygn,
    "har annat än läsrätt": _har_bara_lasratt,
    "har if": _saknar("if"),
    "har continue-on-error": _saknar("continue-on-error"),
    # Ett eget skal kan dölja utfallet, också när det står i `defaults`.
    "har shell": _saknar("shell"),
    "har defaults": _saknar("defaults"),
    "kör inte bara skriptet": _kor_bara_skriptet,
    "ger inte skriptet rätt miljö": _ger_skriptet_miljon,
    "hämtar inte hela historiken": _hamtar_hela_historiken,
}


def _felen(flodet: Flodet) -> list[str]:
    return [felet for felet, uppfyllt in KRAVEN.items() if not uppfyllt(flodet)]


# --- Repots arbetsflöde ---------------------------------------------------------------


@pytest.fixture
def flodet() -> Flodet:
    assert FLODET.exists(), ".github/workflows/kontrollera-main.yml finns inte"
    return yaml.safe_load(FLODET.read_text(encoding="utf-8"))


def test_arbetsflodet_foljer_beslutet(flodet: Flodet) -> None:
    assert _felen(flodet) == []


def _modulerna(noden: ast.AST) -> list[str]:
    if isinstance(noden, ast.Import):
        return [alias.name for alias in noden.names]
    if isinstance(noden, ast.ImportFrom):
        return [noden.module or ""]
    return []


def test_skriptet_anvander_bara_standardbiblioteket() -> None:
    assert SKRIPTET.exists(), "scripts/kontrollera_main.py finns inte"
    tradet = ast.parse(SKRIPTET.read_text(encoding="utf-8"))
    namnen = {namn.split(".")[0] for noden in ast.walk(tradet) for namn in _modulerna(noden)}
    assert namnen - sys.stdlib_module_names == set()


# --- Ändringar som inte får gå igenom -------------------------------------------------


def _i_flodet(flodet: Flodet) -> dict[Any, Any]:
    return flodet


def _i_starten(flodet: Flodet) -> dict[Any, Any]:
    return flodet[STARTAS_AV]


def _i_jobbet(flodet: Flodet) -> dict[Any, Any]:
    return _jobben(flodet)[0]


def _i_steget(flodet: Flodet) -> dict[Any, Any]:
    """Steget som kör skriptet."""
    return next(steget for steget in _stegen(flodet) if "run" in steget)


def _i_utcheckningen(flodet: Flodet) -> dict[Any, Any]:
    return next(steget for steget in _stegen(flodet) if "uses" in steget)


SKRIVRATTEN = {"permissions": {"contents": "write", "pull-requests": "read"}}
FORTSATTER = {"continue-on-error": True}
FILTRET = {"push": {"branches": ["main"], "paths-ignore": ["scripts/**"]}}
EN_GANG_I_VECKAN = {"schedule": [{"cron": "0 3 * * 1"}]}
# Skalet kör skriptet men avslutar alltid med 0.
SKALET = {"shell": 'bash -c "bash {0} || true"'}
FORVALT_SKAL = {"defaults": {"run": SKALET}}
UTAN_STARTPUNKTEN = {"env": {"GH_TOKEN": MILJON["GH_TOKEN"]}}
# Utan `fetch-depth` hämtas bara den senaste commiten.
UTAN_DJUPET = {"with": {"ref": "main", "persist-credentials": False}}


@pytest.mark.parametrize(
    ("platsen", "andringen", "felet"),
    [
        (_i_flodet, SKRIVRATTEN, "har annat än läsrätt"),
        (_i_flodet, {"permissions": "write-all"}, "har annat än läsrätt"),
        (_i_jobbet, SKRIVRATTEN, "har annat än läsrätt"),
        (_i_jobbet, FORTSATTER, "har continue-on-error"),
        (_i_steget, FORTSATTER, "har continue-on-error"),
        (_i_jobbet, {"if": "github.actor != 'prov'"}, "har if"),
        (_i_steget, {"if": "success()"}, "har if"),
        (_i_steget, {"run": f"{KOMMANDOT} || true"}, "kör inte bara skriptet"),
        (_i_steget, SKALET, "har shell"),
        (_i_jobbet, FORVALT_SKAL, "har defaults"),
        (_i_flodet, FORVALT_SKAL, "har defaults"),
        (_i_steget, UTAN_STARTPUNKTEN, "ger inte skriptet rätt miljö"),
        (_i_utcheckningen, UTAN_DJUPET, "hämtar inte hela historiken"),
        (_i_starten, FILTRET, "körs inte efter varje push till main"),
        (_i_starten, EN_GANG_I_VECKAN, "körs inte en gång per dygn"),
    ],
    ids=[
        "skrivratt",
        "write_all",
        "skrivratt_i_jobbet",
        "continue_on_error_pa_jobbet",
        "continue_on_error_pa_steget",
        "if_pa_jobbet",
        "if_pa_steget",
        "utfallet_doljs",
        "shell_pa_steget",
        "defaults_pa_jobbet",
        "defaults_pa_flodet",
        "utan_startpunkten",
        "utan_hela_historiken",
        "filter_pa_filer",
        "en_gang_i_veckan",
    ],
)
def test_en_andring_som_forsvagar_arbetsflodet_ar_ett_fel(
    flodet: Flodet,
    platsen: Callable[[Flodet], dict[Any, Any]],
    andringen: dict[str, Any],
    felet: str,
) -> None:
    platsen(flodet).update(andringen)
    assert felet in _felen(flodet)
