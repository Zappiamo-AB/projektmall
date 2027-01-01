"""Läser `.github/workflows/agentgranskning.yml` för proven av R9 punkt 7, utan att köra något.

Jobben, deras rättigheter och granskarens argument i `claude_args`.
"""

from __future__ import annotations

import shlex
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

import yaml

ROT = Path(__file__).resolve().parents[2]
FLODET = ROT / ".github" / "workflows" / "agentgranskning.yml"
ACTIONEN = "anthropics/claude-code-action@"
UTCHECKNINGEN = "actions/checkout@"


# --- Jobben ---------------------------------------------------------------------------


def flodet() -> dict[str, Any]:
    innehallet: dict[str, Any] = yaml.safe_load(FLODET.read_text(encoding="utf-8"))
    return innehallet


def jobbets_delar(namnet: str) -> dict[str, Any]:
    """Jobbet som det står i arbetsflödet."""
    jobben = flodet()["jobs"]
    assert namnet in jobben, f"arbetsflödet saknar jobbet {namnet}"
    delarna: dict[str, Any] = jobben[namnet]
    return delarna


def rattigheterna(namnet: str) -> dict[str, str]:
    """Jobbets `permissions`, som ersätter arbetsflödets. Utan dem gäller arbetsflödets."""
    i_jobbet = jobbets_delar(namnet).get("permissions")
    gallande = flodet().get("permissions") if i_jobbet is None else i_jobbet
    assert isinstance(gallande, dict), f"{namnet}: rättigheterna räknas inte upp: {gallande}"
    return gallande


def stegen_med(namnet: str, actionen: str) -> list[dict[str, Any]]:
    """Jobbets steg som använder action:en."""
    stegen = jobbets_delar(namnet)["steps"]
    return [steg for steg in stegen if str(steg.get("uses", "")).startswith(actionen)]


# --- Granskaren -----------------------------------------------------------------------


def granskarens_steg() -> dict[str, Any]:
    """Steget med action:en som kör granskaren."""
    [steget] = stegen_med("granska", ACTIONEN)
    return steget


def granskarens_argument(flaggan: str) -> str:
    """Värdet efter flaggan i `claude_args`."""
    argumenten = shlex.split(granskarens_steg()["with"]["claude_args"])
    assert flaggan in argumenten, f"claude_args saknar {flaggan}"
    return argumenten[argumenten.index(flaggan) + 1]


def tillatna_verktyg() -> list[str]:
    return granskarens_argument("--allowedTools").split(",")


def _ar_tillatet(kommandot: str) -> bool:
    """`:*` sist i ett mönster betyder att kommandot börjar så."""
    monstren = [
        verktyg.removeprefix("Bash(").removesuffix(")").replace(":*", "*")
        for verktyg in tillatna_verktyg()
        if verktyg.startswith("Bash(")
    ]
    return any(fnmatchcase(kommandot, monstret) for monstret in monstren)


def de_tillatna(kommandona: list[str]) -> list[str]:
    """Kommandona som granskaren får köra."""
    return [kommandot for kommandot in kommandona if _ar_tillatet(kommandot)]
