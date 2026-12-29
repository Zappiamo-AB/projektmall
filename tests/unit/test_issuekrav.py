"""Hooken `issuekrav` finns och är obligatorisk före `/speckit-specify` (issue #41).

Provet fäller om hooken tas bort, stängs av, blir valfri eller får ett `condition`, eftersom Spec
Kit då hoppar över den eller bara erbjuder den. Det prövar också det som hooken behöver:

- de fem filerna finns, och skillen är en vanlig fil och ingen symlänk,
- tillägget är på i `.registry`, och `extension.yml` ger samma hook vid en ominstallation,
- agenten får köra skillen, och dess brödtext är lika med kommandots.

Andra tilläggs hookar i samma lista prövas inte.

Begränsning: hooken är en instruktion till agenten. Provet visar att den är inkopplad, inte att
agenten följer den.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_ruff import ROT, _skriv_filer

HOOKARNA = Path(".specify/extensions.yml")
REGISTRET = Path(".specify/extensions/.registry")
MANIFESTET = Path(".specify/extensions/issuekrav/extension.yml")
KOMMANDOT = Path(".specify/extensions/issuekrav/commands/hamta.md")
SKILLEN = Path(".claude/skills/speckit-issuekrav-hamta/SKILL.md")
FILERNA = (HOOKARNA, REGISTRET, MANIFESTET, KOMMANDOT, SKILLEN)

TILLAGGET = "issuekrav"
KOMMANDONAMNET = "speckit.issuekrav.hamta"


# --- Läsa filerna -----------------------------------------------------------------------------


def _yaml(rot: Path, filen: Path) -> dict[str, Any]:
    return yaml.safe_load((rot / filen).read_text(encoding="utf-8")) or {}


def _frontmatter_och_brodtext(rot: Path, filen: Path) -> tuple[dict[str, Any], str]:
    _, frontmatter, brodtexten = (rot / filen).read_text(encoding="utf-8").split("---\n", 2)
    return yaml.safe_load(frontmatter) or {}, brodtexten.strip()


def _hooken_i_listan(rot: Path) -> dict[str, Any]:
    """Tilläggets post i `extensions.yml`, eller en tom post om den saknas."""
    posterna = (_yaml(rot, HOOKARNA).get("hooks") or {}).get("before_specify") or []
    return next((post for post in posterna if post.get("extension") == TILLAGGET), {})


def _hooken_i_manifestet(rot: Path) -> dict[str, Any]:
    return (_yaml(rot, MANIFESTET).get("hooks") or {}).get("before_specify") or {}


# --- Bristerna --------------------------------------------------------------------------------


def _filbristerna(rot: Path) -> list[str]:
    saknade = [f"{filen} saknas" for filen in FILERNA if not (rot / filen).is_file()]
    lankade = [f"{filen} är en symlänk" for filen in FILERNA if (rot / filen).is_symlink()]
    return saknade + lankade


def _hookbristerna(filen: Path, hooken: dict[str, Any]) -> list[str]:
    """Det som gör att Spec Kit hoppar över hooken eller bara erbjuder den."""
    if hooken.get("command") != KOMMANDONAMNET:
        return [f"{filen}: hooken saknas"]
    kraven = {
        "är avstängd": hooken.get("enabled", True) is True,
        "är valfri": hooken.get("optional") is False,
        "har ett condition": hooken.get("condition") in (None, ""),
    }
    return [f"{filen}: hooken {bristen}" for bristen, haller in kraven.items() if not haller]


def _registerbristerna(rot: Path) -> list[str]:
    registret = json.loads((rot / REGISTRET).read_text(encoding="utf-8"))
    tillagget = registret.get("extensions", {}).get(TILLAGGET, {"enabled": False})
    pa = tillagget.get("enabled", True) is True
    return [] if pa else [f"{REGISTRET}: tillägget är inte på"]


def _skillbristerna(rot: Path) -> list[str]:
    frontmatter, skillens = _frontmatter_och_brodtext(rot, SKILLEN)
    _, kommandots = _frontmatter_och_brodtext(rot, KOMMANDOT)
    kraven = {
        "agenten får inte köra skillen": frontmatter.get("disable-model-invocation", False)
        is False,
        "brödtexten är tom": skillens != "",
        "brödtexten skiljer sig från kommandots": skillens == kommandots,
    }
    return [f"{SKILLEN}: {bristen}" for bristen, haller in kraven.items() if not haller]


def bristerna(rot: Path = ROT) -> list[str]:
    """Det som hindrar hooken från att köras. Saknas en fil prövas inte innehållet."""
    return _filbristerna(rot) or [
        *_hookbristerna(HOOKARNA, _hooken_i_listan(rot)),
        *_hookbristerna(MANIFESTET, _hooken_i_manifestet(rot)),
        *_registerbristerna(rot),
        *_skillbristerna(rot),
    ]


# --- Repots hook ------------------------------------------------------------------------------


def test_hooken_ar_inkopplad_och_obligatorisk() -> None:
    assert bristerna() == []


# --- Motprov med påhittade filer --------------------------------------------------------------

HOOKPOSTEN = """\
  - extension: issuekrav
    command: speckit.issuekrav.hamta
    enabled: true
    optional: false
    priority: 10
    prompt: Exempel
    description: Exempel
    condition: null
"""
ANNAN_HOOKPOST = """\
  - extension: annat
    command: speckit.annat.exempel
    enabled: false
    optional: true
    condition: exempel
"""
HELA_FILERNA = {
    HOOKARNA: "hooks:\n  before_specify:\n" + HOOKPOSTEN,
    REGISTRET: '{"extensions": {"issuekrav": {"enabled": true}}}\n',
    MANIFESTET: """\
hooks:
  before_specify:
    command: speckit.issuekrav.hamta
    optional: false
""",
    KOMMANDOT: "---\ndescription: Exempel\n---\n\nHämta kraven.\n",
    SKILLEN: """\
---
name: speckit-issuekrav-hamta
disable-model-invocation: false
---

Hämta kraven.
""",
}

# Filen, texten som byts, det den byts mot och bristen som provet ska ge.
FORBJUDNA_BYTEN = {
    "borttagen": (HOOKARNA, HOOKPOSTEN, "", "hooken saknas"),
    "ersatt-av-annan": (HOOKARNA, HOOKPOSTEN, ANNAN_HOOKPOST, "hooken saknas"),
    "annat-kommando": (HOOKARNA, "issuekrav.hamta", "issuekrav.annat", "hooken saknas"),
    "avstangd": (HOOKARNA, "enabled: true", "enabled: false", "hooken är avstängd"),
    "valfri": (HOOKARNA, "optional: false", "optional: true", "hooken är valfri"),
    "utan-optional": (HOOKARNA, "    optional: false\n", "", "hooken är valfri"),
    "condition": (HOOKARNA, "condition: null", "condition: x", "hooken har ett condition"),
    "manifestet-utan-hook": (MANIFESTET, "before_specify", "after_specify", "hooken saknas"),
    "manifestet-valfri": (MANIFESTET, "optional: false", "optional: true", "hooken är valfri"),
    "manifestet-condition": (
        MANIFESTET,
        "optional: false\n",
        "optional: false\n    condition: x\n",
        "hooken har ett condition",
    ),
    "registret-avstangt": (REGISTRET, "true", "false", "tillägget är inte på"),
    "registret-utan-tillagget": (REGISTRET, "issuekrav", "annat", "tillägget är inte på"),
    "skillen-sparrad": (
        SKILLEN,
        "invocation: false",
        "invocation: true",
        "agenten får inte köra skillen",
    ),
    "skillens-text-andrad": (
        SKILLEN,
        "Hämta kraven.",
        "Hoppa över.",
        "brödtexten skiljer sig från kommandots",
    ),
}
TILLATNA_BYTEN = {
    "tomt-condition": (HOOKARNA, "condition: null", 'condition: ""'),
    "utan-condition": (HOOKARNA, "    condition: null\n", ""),
    "utan-enabled": (HOOKARNA, "    enabled: true\n", ""),
    "annat-tillagg-fore": (HOOKARNA, HOOKPOSTEN, ANNAN_HOOKPOST + HOOKPOSTEN),
    "annat-tillagg-efter": (HOOKARNA, HOOKPOSTEN, HOOKPOSTEN + ANNAN_HOOKPOST),
}


def _skriv_med_byte(rot: Path, filen: Path, fore: str, efter: str) -> None:
    """De hela filerna med ett byte i en av dem. Bytet ska träffa, annars prövas inget."""
    assert fore in HELA_FILERNA[filen]
    _skriv_filer(rot, HELA_FILERNA | {filen: HELA_FILERNA[filen].replace(fore, efter)})


def _ta_bort(filen: Path) -> None:
    filen.unlink()


def _gor_till_symlank(filen: Path) -> None:
    malet = filen.with_name("malet")
    filen.rename(malet)
    filen.symlink_to(malet)


def test_hookprovet_godtar_hela_filer(tmp_path: Path) -> None:
    _skriv_filer(tmp_path, HELA_FILERNA)
    assert bristerna(tmp_path) == []


@pytest.mark.parametrize("fallet", FORBJUDNA_BYTEN.values(), ids=FORBJUDNA_BYTEN)
def test_hookprovet_faller_en_hook_som_inte_skulle_koras(
    tmp_path: Path, fallet: tuple[Path, str, str, str]
) -> None:
    filen, fore, efter, bristen = fallet
    _skriv_med_byte(tmp_path, filen, fore, efter)
    assert bristerna(tmp_path) == [f"{filen}: {bristen}"]


@pytest.mark.parametrize(("filen", "fore", "efter"), TILLATNA_BYTEN.values(), ids=TILLATNA_BYTEN)
def test_hookprovet_godtar_det_som_inte_stoppar_hooken(
    tmp_path: Path, filen: Path, fore: str, efter: str
) -> None:
    _skriv_med_byte(tmp_path, filen, fore, efter)
    assert bristerna(tmp_path) == []


def test_hookprovet_faller_tomma_brodtexter(tmp_path: Path) -> None:
    tomma = {
        filen: HELA_FILERNA[filen].replace("Hämta kraven.", "") for filen in (KOMMANDOT, SKILLEN)
    }
    _skriv_filer(tmp_path, HELA_FILERNA | tomma)
    assert bristerna(tmp_path) == [f"{SKILLEN}: brödtexten är tom"]


@pytest.mark.parametrize("filen", FILERNA, ids=str)
@pytest.mark.parametrize(
    ("andringen", "bristen"), [(_ta_bort, "saknas"), (_gor_till_symlank, "är en symlänk")]
)
def test_hookprovet_faller_en_fil_som_saknas_eller_ar_en_symlank(
    tmp_path: Path, filen: Path, andringen: Callable[[Path], None], bristen: str
) -> None:
    _skriv_filer(tmp_path, HELA_FILERNA)
    andringen(tmp_path / filen)
    assert bristerna(tmp_path) == [f"{filen} {bristen}"]
