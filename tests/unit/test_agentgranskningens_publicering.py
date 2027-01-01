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
from test_granskarens_kommandon import GITHUBS, HEMLIGT, MASKEN, TECKNEN

KONTROLLEN = "scripts/betrodd_text.py"
SKRIPTET = "scripts/publicera_granskning.py"
KOMMANDONA = "scripts/granskarens_kommandon.py"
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


@pytest.mark.parametrize(
    "laget",
    [
        Laget(svaret="", etiketten=ETIKETTEN),
        Laget(utskriften="", etiketten=ETIKETTEN),
        Laget(utskriften=HEMLIGT, etiketten=ETIKETTEN),
    ],
    ids=["utan svar", "utan fil", "filen ar inte JSON"],
)
def test_ett_svar_som_inte_gar_att_lasa_gor_granskningen_rod(
    tmp_path: Path, gh_katalogen: Path, laget: Laget
) -> None:
    """Inget publiceras, och etiketten tas ändå bort."""
    korningen = _kor(tmp_path, gh_katalogen, laget)

    assert korningen.granskad, korningen.loggen
    assert korningen.resultaten == {"granska": "failure", "publicera": "success"}, korningen.loggen
    assert korningen.kommentarerna == []
    assert korningen.borttagna_etiketter == BORTTAGEN
    assert HEMLIGT not in korningen.loggen


def test_en_tom_utdata_fran_en_gron_granskning_ger_ett_rott_jobb(
    tmp_path: Path, gh_katalogen: Path
) -> None:
    """Skriptet på `main` som läser svaret skriver inget och lyckas."""
    _skriv_main(tmp_path)
    _skriv(tmp_path / "main" / KOMMANDONA, 'MASKEN = NYCKLARNA = ""\n')
    laget = Laget(svaret="", etiketten=ETIKETTEN)

    korningen = kor_laget(tmp_path, gh_katalogen, {"api": {}}, laget)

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


# --- Loggen är publik -----------------------------------------------------------------


@pytest.mark.parametrize("granskaren_lyckas", [True, False])
def test_en_nyckel_i_svaret_star_inte_i_loggen(
    tmp_path: Path, gh_katalogen: Path, granskaren_lyckas: bool
) -> None:
    posten = {"fil": f"src/{GITHUBS}", "rad": 7, "text": f"Två {GITHUBS}"}
    svaret = {"sammanfattning": f"Ett {GITHUBS}", "radkommentarer": [posten]}
    laget = Laget(svaret=json.dumps(svaret), granskaren_lyckas=granskaren_lyckas)

    korningen = _kor(tmp_path, gh_katalogen, laget)

    assert korningen.granskad, korningen.loggen
    assert TECKNEN not in korningen.loggen
    publicerade = [f"Ett {MASKEN}" in post["text"] for post in korningen.kommentarerna]
    assert publicerade == ([True] if granskaren_lyckas else [])


def test_granskarens_jobb_skriver_inte_svaret_i_loggen(tmp_path: Path, gh_katalogen: Path) -> None:
    korningen = _kor(tmp_path, gh_katalogen, Laget(svaret=SVARET))

    _kontrollera_publicerad(korningen)
    assert "Ett fynd" not in korningen.jobben["granska"].loggen


def _delen(varden: dict[str, Any], *nycklarna: str) -> str:
    return yaml.safe_dump({nyckel: varden.get(nyckel) for nyckel in nycklarna})


@pytest.mark.parametrize("namnet", ["granska", "publicera"])
def test_actionens_egen_utdata_med_svaret_anvands_inte(namnet: str) -> None:
    jobbet = jobbets_delar(namnet)
    delarna = [_delen(steget, "env", "with", "run", "if") for steget in jobbet["steps"]]
    delarna.append(_delen(jobbet, "env", "outputs"))

    assert [delen for delen in delarna if "structured_output" in delen] == []


def test_jobbets_utdata_granskning_kommer_fran_steget_svaret() -> None:
    jobbet = jobbets_delar("granska")
    kommandona = [steget["run"] for steget in jobbet["steps"] if steget.get("id") == "svaret"]

    assert len(kommandona) == 1
    assert f"python3 -I {MAIN_SKRIPT}/{KOMMANDONA} --svaret " in kommandona[0]
    assert "steps.svaret.outputs." in jobbet["outputs"]["granskning"]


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
