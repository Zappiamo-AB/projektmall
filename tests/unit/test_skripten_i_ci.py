"""Skripten som CI kör är skyddade i en autonom session (beslut R6 punkt 2, #72).

Provet läser arbetsflödena i `.github/workflows/` och samlar skripten i `scripts/` som de kör,
också från utcheckningen av `main` i `main-skript/`, och modulerna i `scripts/` som skripten
importerar, i flera led. Vart och ett ska vara skyddat av kärnan eller av projektets inställning.

Gränsen: provet läser `run` och `with` i arbetsflödenas steg, och `import modul` och
`from modul import x` för filer direkt i `scripts/`. Det ser inte:

- skript som körs med `working-directory: scripts` eller efter `cd scripts`,
- sökvägar i `env`,
- `python3 -m scripts.x` och `from scripts.x import`,
- moduler i underkataloger,
- egna actions i `.github/actions/`,
- skript som ett annat skript startar som process.

Ett projekt som gör så för in skriptet i skyddet för hand.
"""

import ast
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import agentskyddat
from agentprojekt import Projekt

ROT = Path(__file__).resolve().parents[2]
TOMT = Projekt(namn="tomt", repo="Zappiamo-AB/tomt")

SKRIPTET = re.compile(r"(?<![\w-])scripts/[\w/-]+\.(?:py|sh)\b")

# Skript som mallens arbetsflöden kör. Hittas de inte har provet slutat läsa arbetsflödena.
# `granskarens_kommandon.py` och `publicera_granskning.py` körs bara från `main-skript/`.
KANDA_SKRIPT = {
    "scripts/agarens_godkannande.py",
    "scripts/betrodd_text.py",
    "scripts/dokumentandring.py",
    "scripts/granskarens_kommandon.py",
    "scripts/konflikter.py",
    "scripts/kontrollera_main.py",
    "scripts/matt.py",
    "scripts/matt_insamling.py",
    "scripts/publicera_granskning.py",
    "scripts/uppgifter.py",
}


# --- Skripten i arbetsflödena ----------------------------------------------------------------


def _stegen(arbetsflodet: Path) -> Iterator[dict[str, Any]]:
    innehallet = yaml.safe_load(arbetsflodet.read_text(encoding="utf-8"))
    for jobbet in innehallet["jobs"].values():
        yield from jobbet.get("steps", [])


def _stegets_text(steget: dict[str, Any]) -> str:
    """Kommandona i `run` och indata till en action, till exempel granskarens verktyg."""
    return "\n".join([steget.get("run", ""), *map(str, steget.get("with", {}).values())])


def _skripten_i_arbetsflodena(rot: Path) -> set[str]:
    """Skripten i `scripts/` som finns i repot och som ett steg nämner."""
    texterna = [
        _stegets_text(steget)
        for arbetsflodet in (rot / ".github" / "workflows").glob("*.y*ml")
        for steget in _stegen(arbetsflodet)
    ]
    namnda = set(SKRIPTET.findall("\n".join(texterna)))
    return {skript for skript in namnda if (rot / skript).is_file()}


# --- Modulerna som skripten importerar -------------------------------------------------------


def _modulnamnen(noden: ast.AST) -> list[str]:
    if isinstance(noden, ast.Import):
        return [alias.name for alias in noden.names]
    if isinstance(noden, ast.ImportFrom):
        return [noden.module or ""]
    return []


def _importerade(rot: Path, skript: str) -> set[str]:
    """Modulerna i `scripts/` som skriptet importerar, också inne i en funktion."""
    if not skript.endswith(".py"):
        return set()
    tradet = ast.parse((rot / skript).read_text(encoding="utf-8"))
    namnen = {namn.split(".")[0] for noden in ast.walk(tradet) for namn in _modulnamnen(noden)}
    return {f"scripts/{namn}.py" for namn in namnen if (rot / "scripts" / f"{namn}.py").is_file()}


def _med_importerna(rot: Path, skripten: set[str]) -> set[str]:
    """Skripten och allt i `scripts/` som de importerar, i alla led."""
    klara: set[str] = set()
    kvar = set(skripten)
    while kvar:
        skript = kvar.pop()
        klara.add(skript)
        kvar |= _importerade(rot, skript) - klara
    return klara


def _oskyddade(rot: Path, projekt: Projekt) -> list[str]:
    skyddat, _ = agentskyddat.skyddade_monster(projekt)
    kors = _med_importerna(rot, _skripten_i_arbetsflodena(rot))
    return sorted(skript for skript in kors if not skyddat.fullmatch(skript.casefold()))


# --- Repots arbetsflöden ---------------------------------------------------------------------


def test_provet_hittar_skripten_som_arbetsflodena_kor() -> None:
    saknas = sorted(KANDA_SKRIPT - _skripten_i_arbetsflodena(ROT))
    assert not saknas, f"hittas inte i .github/workflows/: {saknas}"


def test_varje_skript_som_ci_kor_ar_skyddat() -> None:
    oskyddade = _oskyddade(ROT, agentskyddat.PROJEKT)
    assert not oskyddade, (
        f"CI kör skript som en autonom session får ändra: {oskyddade}. För in mallens skript i "
        "KARNANS_FILER i scripts/agentskyddat.py, och skript som bara projektets egna "
        "arbetsflöden kör under skyddat.filer i agent/projekt.json."
    )


# --- Ett exempelrepo, som visar att provet fäller --------------------------------------------

ARBETSFLODET = """\
on: push
jobs:
  prov:
    runs-on: ubuntu-latest
    steps:
      # python3 scripts/bara_i_en_kommentar.py
      - uses: actions/checkout@v4
      - run: python3 {kommandot}
"""


@pytest.fixture
def exempelrepo(tmp_path: Path) -> Path:
    """`eget.py` importerar `led_ett.py`, som importerar `led_tva.py` inne i en funktion."""
    filerna = {
        "eget.py": "import json\nimport led_ett\n",
        "led_ett.py": "def kor():\n    from led_tva import x\n    return x\n",
        "led_tva.py": "import led_ett\nx = 1\n",
        "bara_i_en_kommentar.py": "",
    }
    (tmp_path / "scripts").mkdir()
    for namn, innehall in filerna.items():
        (tmp_path / "scripts" / namn).write_text(innehall, encoding="utf-8")
    return tmp_path


def _skriv_arbetsflodet(rot: Path, kommandot: str) -> None:
    katalog = rot / ".github" / "workflows"
    katalog.mkdir(parents=True)
    text = ARBETSFLODET.format(kommandot=kommandot)
    (katalog / "prov.yml").write_text(text, encoding="utf-8")


@pytest.mark.parametrize(
    "kommandot",
    ["scripts/eget.py", "-I main-skript/scripts/eget.py", "./scripts/eget.py --flagga"],
)
def test_ett_oskyddat_skript_och_dess_moduler_i_flera_led_falls(
    exempelrepo: Path, kommandot: str
) -> None:
    _skriv_arbetsflodet(exempelrepo, kommandot)
    forvantat = ["scripts/eget.py", "scripts/led_ett.py", "scripts/led_tva.py"]
    assert _oskyddade(exempelrepo, TOMT) == forvantat


def test_skript_i_projektets_installning_godtas(exempelrepo: Path) -> None:
    """Modulen som saknas i inställningen fälls, men inte de som står där."""
    _skriv_arbetsflodet(exempelrepo, "scripts/eget.py")
    projekt = Projekt(
        namn="eget",
        repo="Zappiamo-AB/eget",
        skyddade_filer=("scripts/eget.py", "scripts/led_ett.py"),
    )
    assert _oskyddade(exempelrepo, projekt) == ["scripts/led_tva.py"]
