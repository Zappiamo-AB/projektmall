"""Granskningen och publiceringen är två jobb (beslut R9 punkt 7, #78).

Jobbet `granska` läser och lämnar sitt svar som utdata. Jobbet `publicera` skriver på PR:en med
skriptet från `main`. Jobben körs på låtsas (`granskningsflodet.py`), där `gh` bara får skriva i
ett jobb med `pull-requests: write`. Skriptets egna svar prövas i `test_publicera_granskning.py`.
"""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from arbetsflodet import (
    ACTIONEN,
    ROT,
    UTCHECKNINGEN,
    de_tillatna,
    flodet,
    granskarens_argument,
    jobbets_delar,
    rattigheterna,
    stegen_med,
    tillatna_verktyg,
)
from granskningsflodet import COMMITEN, MAIN_SKRIPT, Korningen, Laget, kor_laget
from lasgh import INGEN_KOMMENTAR, skriv_gh

KONTROLLEN = "scripts/betrodd_text.py"
SKRIPTET = "scripts/publicera_granskning.py"
ETIKETTEN = "granska-igen"
BORTTAGEN = [{"pr": "21", "etiketten": ETIKETTEN}]
SAMMANFATTNINGEN = "## Agentgranskning av 0123456\n\nEtt fynd i `src/pris.py`: 'priset' är \"fel\"."
RADKOMMENTAREN = {"fil": "src/pris.py", "rad": 7, "text": "Fel pris."}
SVARET = json.dumps({"sammanfattning": SAMMANFATTNINGEN, "radkommentarer": [RADKOMMENTAREN]})

HOPPA_OVER = 'print("Text från nagon-annan.")\nraise SystemExit(3)\n'
FRAN_PREN = 'print("koden från PR:en kördes")\n'


@pytest.fixture(scope="module")
def gh_katalogen(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return skriv_gh(tmp_path_factory.mktemp("gh"))


def _skriv(fil: Path, texten: str) -> None:
    fil.parent.mkdir(parents=True, exist_ok=True)
    fil.write_text(texten, encoding="utf-8")


def _skriv_main(katalog: Path, kontrollen: str = "") -> None:
    """Skripten på `main`, utom kontrollen av avsändarna. En tom fil svarar att PR:en ska
    granskas."""
    shutil.copytree(ROT / "scripts", katalog / "main/scripts")
    _skriv(katalog / "main" / KONTROLLEN, kontrollen)


def _kor(katalog: Path, gh: Path, laget: Laget, **svaren: Any) -> Korningen:
    """Körningen när kontrollen svarar att PR:en ska granskas."""
    _skriv_main(katalog)
    return kor_laget(katalog, gh, {"api": {}} | svaren, laget)


# --- Publiceringen --------------------------------------------------------------------


def _kontrollera_publicerad(korningen: Korningen) -> None:
    assert korningen.resultaten == {"granska": "success", "publicera": "success"}, korningen.loggen
    [kommentaren] = korningen.kommentarerna
    assert kommentaren["pr"] == "21"
    assert kommentaren["text"].rstrip("\n") == SAMMANFATTNINGEN
    [radkommentaren] = korningen.radkommentarerna
    platsen = {namn: radkommentaren[namn] for namn in ("pr", "path", "line", "commit_id")}
    assert platsen == {"pr": "21", "path": "src/pris.py", "line": 7, "commit_id": COMMITEN}


def test_granskarens_svar_publiceras_pa_pren(tmp_path: Path, gh_katalogen: Path) -> None:
    korningen = _kor(tmp_path, gh_katalogen, Laget(svaret=SVARET))

    _kontrollera_publicerad(korningen)


def test_publiceringen_kor_ingen_kod_fran_pren(tmp_path: Path, gh_katalogen: Path) -> None:
    """PR:en har ett eget skript och moduler med samma namn som standardbibliotekets."""
    for namnet in (SKRIPTET, "json.py", "subprocess.py", "scripts/json.py"):
        _skriv(tmp_path / "pr" / namnet, FRAN_PREN)

    korningen = _kor(tmp_path, gh_katalogen, Laget(svaret=SVARET))

    _kontrollera_publicerad(korningen)
    assert "koden från PR:en kördes" not in korningen.loggen


def test_har_granskaren_misslyckats_publiceras_inget(tmp_path: Path, gh_katalogen: Path) -> None:
    """Etiketten tas ändå bort."""
    laget = Laget(svaret=SVARET, granskaren_lyckas=False, etiketten=ETIKETTEN)

    korningen = _kor(tmp_path, gh_katalogen, laget)

    assert korningen.resultaten == {"granska": "failure", "publicera": "success"}, korningen.loggen
    assert korningen.kommentarerna == []
    assert korningen.radkommentarerna == []
    assert korningen.borttagna_etiketter == BORTTAGEN


def test_en_publicering_som_misslyckas_ger_ett_rott_jobb(
    tmp_path: Path, gh_katalogen: Path
) -> None:
    """Etiketten tas ändå bort."""
    laget = Laget(svaret=SVARET, etiketten=ETIKETTEN)

    korningen = _kor(tmp_path, gh_katalogen, laget, **INGEN_KOMMENTAR)

    assert korningen.resultaten == {"granska": "success", "publicera": "failure"}, korningen.loggen
    assert korningen.borttagna_etiketter == BORTTAGEN


def test_ett_tomt_svar_fran_en_lyckad_granskning_ger_ett_rott_jobb(
    tmp_path: Path, gh_katalogen: Path
) -> None:
    korningen = _kor(tmp_path, gh_katalogen, Laget(svaret="", etiketten=ETIKETTEN))

    assert korningen.granskad, korningen.loggen
    assert korningen.resultaten == {"granska": "success", "publicera": "failure"}, korningen.loggen
    assert korningen.kommentarerna == []
    assert korningen.borttagna_etiketter == BORTTAGEN


def test_appens_pr_som_hoppas_over_utan_isoleringen_ger_inget_rott_jobb(
    tmp_path: Path, gh_katalogen: Path
) -> None:
    """Granskaren körs inte, så utdatan är tom fast avsändarna är betrodda."""
    laget = Laget(fran_appen=True, isoleringen_lyckas=False)

    korningen = _kor(tmp_path, gh_katalogen, laget)

    assert not korningen.granskad, korningen.loggen
    assert "::warning::bubblewrap" in korningen.loggen
    assert korningen.resultaten == {"granska": "success", "publicera": "success"}, korningen.loggen
    assert korningen.kommentarerna == []


def test_nar_granskningen_hoppas_over_skrivs_bara_beskedet(
    tmp_path: Path, gh_katalogen: Path
) -> None:
    laget = Laget(svaret=SVARET, etiketten=ETIKETTEN)

    _skriv_main(tmp_path, HOPPA_OVER)
    korningen = kor_laget(tmp_path, gh_katalogen, {"api": {}}, laget)

    assert korningen.resultaten == {"granska": "success", "publicera": "success"}, korningen.loggen
    [kommentaren] = korningen.kommentarerna
    assert kommentaren["text"].startswith("## Agentgranskning hoppades över\n")
    assert "Text från nagon-annan." in kommentaren["text"]
    assert korningen.radkommentarerna == []
    assert korningen.borttagna_etiketter == BORTTAGEN


@pytest.mark.parametrize(
    ("laget", "granskas"),
    [
        (Laget(har_inloggning=False, fran_fork=True), "success"),
        (Laget(har_inloggning=False, fran_fork=True, etiketten=ETIKETTEN), "success"),
        (Laget(utkast=True), "skipped"),
        (Laget(etiketten="en-annan-etikett"), "skipped"),
    ],
    ids=["fork", "fork med etiketten", "utkast", "en annan etikett"],
)
def test_publiceringen_startar_inte(
    tmp_path: Path, gh_katalogen: Path, laget: Laget, granskas: str
) -> None:
    """För en PR från en fork, eller när `granska` inte har startat."""
    korningen = _kor(tmp_path, gh_katalogen, laget)

    assert korningen.resultaten == {"granska": granskas, "publicera": "skipped"}, korningen.loggen


# --- Jobbens rättigheter och innehåll -------------------------------------------------


def test_granskaren_har_bara_lasratt() -> None:
    assert rattigheterna("granska") == {
        "contents": "read",
        "pull-requests": "read",
        "checks": "read",
        "statuses": "read",
    }


def test_publiceringen_har_bara_skrivratt_i_pren() -> None:
    assert rattigheterna("publicera") == {"contents": "read", "pull-requests": "write"}


def test_arbetsflodet_ger_ingen_skrivratt_till_alla_jobb() -> None:
    gemensamma = flodet().get("permissions")

    assert isinstance(gemensamma, dict), f"rättigheterna räknas inte upp: {gemensamma}"
    assert set(gemensamma.values()) <= {"read", "none"}


def test_publiceringen_har_ingen_ai() -> None:
    assert stegen_med("publicera", ACTIONEN) == []
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in yaml.safe_dump(jobbets_delar("publicera"))


def test_publiceringen_checkar_bara_ut_main() -> None:
    utcheckningarna = [steget["with"] for steget in stegen_med("publicera", UTCHECKNINGEN)]

    platserna = [
        (utcheckning.get("ref"), utcheckning.get("path")) for utcheckning in utcheckningarna
    ]
    assert platserna == [("main", MAIN_SKRIPT)]


# --- Granskarens verktyg --------------------------------------------------------------


def test_granskaren_far_inte_kora_kommandon_som_publicerar() -> None:
    kommandona = [
        "gh pr comment 21 --body prov",
        "gh pr comment 21 --body-file -",
        "gh pr review 21 --comment --body prov",
        "gh pr edit 21 --add-label prov",
        "gh issue comment 21 --body prov",
        "gh api --method POST repos/Exempel/projektet/pulls/21/comments --input -",
        f"python3 -E -s {MAIN_SKRIPT}/{SKRIPTET} 21 {COMMITEN}",
    ]

    assert de_tillatna(kommandona) == []


def test_granskarens_andra_verktyg_laser_bara() -> None:
    andra = {verktyg for verktyg in tillatna_verktyg() if not verktyg.startswith("Bash(")}

    # StructuredOutput är verktyget som Claude Code lämnar svaret enligt schemat med.
    assert andra - {"StructuredOutput"} == {"Read(./**)", "Glob", "Grep"}


def test_granskaren_far_lasa_det_den_laste_forut() -> None:
    kommandona = [
        f"python3 -E -s {MAIN_SKRIPT}/{KONTROLLEN} pr 21",
        f"python3 -E -s {MAIN_SKRIPT}/{KONTROLLEN} issue 12",
        "gh pr diff 21",
        "gh pr checks 21",
        "git diff HEAD~1",
        "git log -3",
        "git show HEAD",
    ]

    assert de_tillatna(kommandona) == kommandona


def test_schemat_har_sammanfattningen_och_radkommentarerna() -> None:
    schemat = json.loads(granskarens_argument("--json-schema"))

    assert schemat["type"] == "object"
    assert set(schemat["required"]) == {"sammanfattning", "radkommentarer"}
    assert schemat["properties"]["sammanfattning"]["type"] == "string"
    radkommentarer = schemat["properties"]["radkommentarer"]
    assert radkommentarer["type"] == "array"
    posten = radkommentarer["items"]
    assert set(posten["required"]) == {"fil", "rad", "text"}
    typerna = {namn: faltet["type"] for namn, faltet in posten["properties"].items()}
    assert typerna == {"fil": "string", "rad": "integer", "text": "string"}
    assert posten["properties"]["rad"]["minimum"] == 1


def test_svaret_ar_jobbets_utdata_granskning() -> None:
    assert "structured_output" in jobbets_delar("granska")["outputs"]["granskning"]
