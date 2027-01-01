"""Dependabot föreslår nya huvudversioner av actions, sju dagar efter att de kom (issue #54)."""

from pathlib import Path
from typing import Any

import pytest
import yaml

DEPENDABOT = Path(__file__).resolve().parents[2] / ".github" / "dependabot.yml"
HUVUDVERSION = "version-update:semver-major"


def _actions_installningar() -> dict[str, Any]:
    uppdateringarna = yaml.safe_load(DEPENDABOT.read_text(encoding="utf-8"))["updates"]
    [actions] = [en for en in uppdateringarna if en["package-ecosystem"] == "github-actions"]
    return actions


def _hindrar_huvudversioner(regeln: dict[str, Any]) -> bool:
    """En regel utan `update-types` gäller alla versioner som den träffar."""
    return HUVUDVERSION in regeln.get("update-types", [HUVUDVERSION])


def test_dependabot_foreslar_nya_huvudversioner_av_actions() -> None:
    reglerna = _actions_installningar().get("ignore", [])
    assert [regeln for regeln in reglerna if _hindrar_huvudversioner(regeln)] == []


def test_dependabot_vantar_sju_dagar_med_en_ny_version_av_en_action() -> None:
    assert _actions_installningar()["cooldown"] == {"default-days": 7}


@pytest.mark.parametrize(
    ("regeln", "hindrar"),
    [
        ({"dependency-name": "*", "update-types": [HUVUDVERSION]}, True),
        ({"dependency-name": "actions/checkout"}, True),
        ({"dependency-name": "*", "update-types": ["version-update:semver-patch"]}, False),
    ],
    ids=["huvudversioner", "alla_versioner", "bara_rattelser"],
)
def test_en_regel_som_hindrar_huvudversioner_hittas(regeln: dict[str, Any], hindrar: bool) -> None:
    assert _hindrar_huvudversioner(regeln) is hindrar
