"""Inget döljer ett fel i jobbet *Arbetssättets verktyg* (beslut R1 punkt 5, issue #34 och #35).

De här nycklarna är förbjudna, oavsett värde, så att ett fynd inte kan döljas:

- `continue-on-error` och `if` på stegen och jobbet,
- `shell` på stegen, och `defaults.run.shell` på jobbet och flödet,
- `needs` på jobbet.

Provet läser `ci.yml` utan att köra något. Ruffstegets rader prövas i `test_ruff.py`.

Begränsning: provet körs i samma jobb. Om pytest-steget eller jobbet hoppas över, eller om
pytest-steget har `continue-on-error` eller ett `shell` som döljer felet, stoppar det därför inte
ändringen i CI. Då fångas den bara när proven körs på annat håll eller i granskningen.

Utan prov: `|| true` på pytest-steget, andra rader i shellchecksteget, till exempel `set +e` eller
`exit 0`, och `working-directory`, som kan ge ruff en smalare sökväg. De fångas i granskningen.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from test_ruff import CI, ROT, _skriv_filer

# Nycklarna per del av flödet. En punkt skiljer nivåerna åt, så att andra nycklar under
# `defaults.run`, som `working-directory`, är tillåtna.
FORBJUDNA_I_FLODET = ("defaults.run.shell",)
FORBJUDNA_I_JOBBET = ("continue-on-error", "if", "needs", "defaults.run.shell")
FORBJUDNA_I_STEGEN = ("continue-on-error", "if", "shell")


# --- Läsa flödet ------------------------------------------------------------------------------


def _flodet(rot: Path) -> dict[str, Any]:
    flodet: dict[str, Any] = yaml.safe_load((rot / CI).read_text(encoding="utf-8"))
    return flodet


def _verktygsjobbet(flodet: dict[str, Any]) -> dict[str, Any]:
    """Jobbet `verktyg`, som ska finnas och ha steg. Annars skulle provet inte pröva något."""
    jobbet = flodet["jobs"].get("verktyg")
    assert jobbet, "ci.yml saknar jobbet verktyg"
    assert jobbet.get("steps"), "jobbet verktyg har inga steg"
    return jobbet


def _delarna(flodet: dict[str, Any]) -> list[tuple[str, dict[str, Any], tuple[str, ...]]]:
    """Flödet, jobbet och vart och ett av stegen: namnet, delen och nycklarna som är förbjudna."""
    jobbet = _verktygsjobbet(flodet)
    stegen = [
        (f"steg {nummer}", steg, FORBJUDNA_I_STEGEN)
        for nummer, steg in enumerate(jobbet["steps"], start=1)
    ]
    return [
        ("flödet", flodet, FORBJUDNA_I_FLODET),
        ("jobbet", jobbet, FORBJUDNA_I_JOBBET),
        *stegen,
    ]


def _har_nyckeln(delen: dict[str, Any], nyckel: str) -> bool:
    """Om den punktseparerade nyckeln finns i delen, oavsett värde."""
    *nivaerna, sista = nyckel.split(".")
    for nivan in nivaerna:
        delen = delen.get(nivan) or {}
    return sista in delen


def forbjudna_nycklarna(rot: Path = ROT) -> list[tuple[str, str]]:
    """De förbjudna nycklarna som finns, som par av delen och nyckeln."""
    return [
        (namnet, nyckel)
        for namnet, delen, nycklarna in _delarna(_flodet(rot))
        for nyckel in nycklarna
        if _har_nyckeln(delen, nyckel)
    ]


# --- Det riktiga flödet -----------------------------------------------------------------------


def test_verktygsjobbet_har_ingen_nyckel_som_kan_dolja_ett_fel() -> None:
    assert forbjudna_nycklarna() == []


# --- Motprov med påhittade flöden -------------------------------------------------------------

RENT_FLODE = """\
name: Exempel
jobs:
  verktyg:
    runs-on: ubuntu-latest
    steps:
      - uses: exempel/checkout@v1
      - name: Prov
        run: prov
      - name: Lint
        run: lint
  annat:
    runs-on: ubuntu-latest
    steps:
      - name: Annat
        run: annat
"""
# Raden i det rena flödet som nyckeln skrivs efter, och nyckelns indrag.
PLATSERNA = {
    "flödet": ("name: Exempel\n", 0),
    "jobbet": ("  verktyg:\n", 4),
    "steg 1": ("      - uses: exempel/checkout@v1\n", 8),
    "steg 2": ("      - name: Prov\n", 8),
    "steg 3": ("      - name: Lint\n", 8),
}
PLATSERNA_I_ETT_ANNAT_JOBB = {
    "jobbet": ("  annat:\n", 4),
    "steget": ("      - name: Annat\n", 8),
}

# Fallen i beslutet med påhittade värden. De står för sig, och inte som en slinga över de
# förbjudna nycklarna ovan, så att motproven faller om en nyckel tas bort där.
VILLKOR = ("true", "false", "${{ always() }}")
SKAL = ("bash", "sh", "bash {0}")
STEGFALLEN = {"continue-on-error": VILLKOR, "if": VILLKOR, "shell": SKAL}
JOBBFALLEN = {
    "continue-on-error": VILLKOR,
    "if": VILLKOR,
    "needs": ("annat", "[annat]"),
    "defaults.run.shell": SKAL,
}
FALLEN_PER_DEL = {
    "flödet": {"defaults.run.shell": SKAL},
    "jobbet": JOBBFALLEN,
    "steg 1": STEGFALLEN,
    "steg 2": STEGFALLEN,
    "steg 3": STEGFALLEN,
}
FORBJUDNA_FALL = [
    (delen, nyckel, varde)
    for delen, fallen in FALLEN_PER_DEL.items()
    for nyckel, vardena in fallen.items()
    for varde in vardena
]
FALL_I_ETT_ANNAT_JOBB = [
    (delen, nyckel, vardena[0])
    for delen, fallen in {"jobbet": JOBBFALLEN, "steget": STEGFALLEN}.items()
    for nyckel, vardena in fallen.items()
]


def _nyckelraderna(nyckel: str, varde: str, indraget: int) -> str:
    """Den punktseparerade nyckeln som YAML, med en rad per nivå och värdet på den sista."""
    raderna = [
        f"{' ' * (indraget + 2 * djupet)}{nivan}:" for djupet, nivan in enumerate(nyckel.split("."))
    ]
    return "\n".join(raderna) + f" {varde}\n"


def _skriv_flodet(rot: Path, plats: tuple[str, int], nyckel: str, varde: str) -> None:
    """Det rena flödet med nyckeln tillagd på platsen."""
    raden, indraget = plats
    tillagget = _nyckelraderna(nyckel, varde, indraget)
    _skriv_filer(rot, {CI: RENT_FLODE.replace(raden, raden + tillagget)})


def test_villkorsprovet_godtar_ett_rent_flode(tmp_path: Path) -> None:
    _skriv_filer(tmp_path, {CI: RENT_FLODE})
    assert forbjudna_nycklarna(tmp_path) == []


@pytest.mark.parametrize(("delen", "nyckel", "varde"), FORBJUDNA_FALL)
def test_villkorsprovet_faller_nyckeln_oavsett_varde(
    tmp_path: Path, delen: str, nyckel: str, varde: str
) -> None:
    _skriv_flodet(tmp_path, PLATSERNA[delen], nyckel, varde)
    assert forbjudna_nycklarna(tmp_path) == [(delen, nyckel)]


@pytest.mark.parametrize(("delen", "nyckel", "varde"), FALL_I_ETT_ANNAT_JOBB)
def test_villkorsprovet_godtar_nyckeln_i_ett_annat_jobb(
    tmp_path: Path, delen: str, nyckel: str, varde: str
) -> None:
    _skriv_flodet(tmp_path, PLATSERNA_I_ETT_ANNAT_JOBB[delen], nyckel, varde)
    assert forbjudna_nycklarna(tmp_path) == []


@pytest.mark.parametrize("delen", ["flödet", "jobbet"])
def test_villkorsprovet_godtar_defaults_run_med_bara_working_directory(
    tmp_path: Path, delen: str
) -> None:
    _skriv_flodet(tmp_path, PLATSERNA[delen], "defaults.run.working-directory", "exempel")
    assert forbjudna_nycklarna(tmp_path) == []


@pytest.mark.parametrize(
    ("flodet", "felet"),
    [
        ("jobs:\n  annat:\n    steps:\n      - run: annat\n", "saknar jobbet verktyg"),
        ("jobs:\n  verktyg:\n    runs-on: ubuntu-latest\n", "har inga steg"),
        ("jobs:\n  verktyg:\n    steps: []\n", "har inga steg"),
    ],
    ids=["utan-jobbet", "utan-steps", "tom-steps"],
)
def test_villkorsprovet_faller_ett_flode_utan_jobbet_eller_dess_steg(
    tmp_path: Path, flodet: str, felet: str
) -> None:
    _skriv_filer(tmp_path, {CI: flodet})
    with pytest.raises(AssertionError, match=felet):
        forbjudna_nycklarna(tmp_path)
