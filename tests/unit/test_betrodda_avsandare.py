"""Listan med betrodda avsändare, `config/betrodda.toml` (beslut R9 punkt 1).

Proven läser den riktiga listan i repot och jämför den med källorna: appen i
`agent/projekt.json`, markörerna i `scripts/matt.py` och `scripts/konflikter.py` och rubriken i
skillen `granska-pr`.
"""

import json
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import konflikter
import matt

ROT = Path(__file__).resolve().parents[2]
CI = "github-actions[bot]"
AGENTGRANSKNINGEN = "## Agentgranskning"


@pytest.fixture
def listan() -> dict[str, Any]:
    return tomllib.loads((ROT / "config" / "betrodda.toml").read_text(encoding="utf-8"))


def _saknade_appar(listan: dict[str, Any], projektet: dict[str, Any]) -> list[str]:
    """Projektets app med ändelsen `[bot]` när den är ifylld men inte står i `avsandare`."""
    namnet = projektet["app"]["namn"]
    if not namnet or f"{namnet}[bot]" in listan["avsandare"]:
        return []
    return [f"{namnet}[bot]"]


def test_appen_i_projektets_installningar_star_i_listan(listan: dict[str, Any]) -> None:
    projektet = json.loads((ROT / "agent" / "projekt.json").read_text(encoding="utf-8"))

    assert _saknade_appar(listan, projektet) == []


@pytest.mark.parametrize(
    ("avsandare", "saknade"),
    [
        (["agaren"], ["prov-agent[bot]"]),
        (["agaren", "prov-agent"], ["prov-agent[bot]"]),
        (["agaren", "prov-agent[bot]"], []),
    ],
    ids=["appen saknas", "appen utan andelsen", "appen finns"],
)
def test_kontrollen_faller_nar_en_ifylld_app_saknas(
    avsandare: list[str], saknade: list[str]
) -> None:
    projektet = {"app": {"namn": "prov-agent"}}

    assert _saknade_appar({"avsandare": avsandare}, projektet) == saknade


def test_agaren_star_i_listan(listan: dict[str, Any]) -> None:
    manniskor = [namn for namn in listan["avsandare"] if not namn.endswith("[bot]")]

    assert manniskor, listan


def test_github_actions_ar_betrodd_bara_med_markor(listan: dict[str, Any]) -> None:
    assert CI in listan["med_markor"]
    assert CI not in listan["avsandare"]


def test_dependabot_ar_inte_betrodd(listan: dict[str, Any]) -> None:
    assert "dependabot[bot]" not in listan["avsandare"] + listan["med_markor"]


def test_mattens_markor_star_i_listan(listan: dict[str, Any]) -> None:
    assert matt.MARKOR in listan["markorer"]


def test_konfliktkommentarens_markor_star_i_listan(listan: dict[str, Any]) -> None:
    assert konflikter.MARKOR in listan["markorer"]


def test_codescene_star_bland_verktygsbotarna(listan: dict[str, Any]) -> None:
    assert any("codescene" in namn for namn in listan["verktygsbotar"]), listan


def test_codeql_star_bland_verktygsbotarna(listan: dict[str, Any]) -> None:
    """CodeQL kommenterar som GitHubs app för kodskanning."""
    assert "github-advanced-security[bot]" in listan["verktygsbotar"]


def test_verktygsbotarna_ar_inte_betrodda(listan: dict[str, Any]) -> None:
    assert set(listan["verktygsbotar"]) & {*listan["avsandare"], *listan["med_markor"]} == set()


def test_agentgranskningens_rubrik_star_i_listan_och_i_skillen(listan: dict[str, Any]) -> None:
    skillen = (ROT / ".claude/skills/granska-pr/SKILL.md").read_text(encoding="utf-8")

    assert AGENTGRANSKNINGEN in listan["markorer"]
    assert any(rad.startswith(AGENTGRANSKNINGEN) for rad in skillen.splitlines())


def test_listan_har_en_tabell_for_boarden(listan: dict[str, Any]) -> None:
    assert isinstance(listan["boarden"], dict)
