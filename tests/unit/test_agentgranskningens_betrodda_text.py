"""Agentgranskningen i CI läser bara betrodd text (beslut R9 punkt 7).

Arbetsflödet checkar ut `main` i `main-skript/` och frågar skriptet därifrån om PR:en ska
granskas. Proven kör jobben på låtsas (`granskningsflodet.py`), först med ett låtsasskript
som svarar med en viss svarskod och sedan med det riktiga skriptet och en PR som försöker ändra
sin egen kontroll. Skriptets egna svar prövas i `test_betrodd_text.py`.
"""

from pathlib import Path
from typing import Any

import pytest
from arbetsflodet import de_tillatna
from granskningsflodet import MAIN_SKRIPT, Korningen, kor_jobben
from lasgh import AGAREN, ANNAN, LISTAN, Projektet, objekt, sidor, skriv_gh

SKRIPTET = "scripts/betrodd_text.py"
PUBLICERINGEN = "scripts/publicera_granskning.py"
KOMMANDONA = "scripts/granskarens_kommandon.py"
RUBRIKEN = "## Agentgranskning hoppades över"
FRAGAN = "granskas 21"
SLAGEN = ("pr 21", "issue 12")

# Skriver ner frågan bredvid `main`, så att provet ser att det var skriptet som svarade.
LATSASSKRIPTET = """\
import sys
from pathlib import Path

(Path(__file__).resolve().parents[2] / "fragan.txt").write_text(" ".join(sys.argv[1:]))
print("{skalet}")
sys.exit({koden})
"""


@pytest.fixture(scope="module")
def gh_katalogen(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return skriv_gh(tmp_path_factory.mktemp("gh"))


def _skriv(fil: Path, texten: str) -> None:
    fil.parent.mkdir(parents=True, exist_ok=True)
    fil.write_text(texten, encoding="utf-8")


# --- Kontrollens svar avgör om granskaren körs --------------------------------------------


def _skriv_latsasskriptet(katalog: Path, koden: int) -> None:
    latsasskriptet = LATSASSKRIPTET.format(skalet=f"Text från {ANNAN}.", koden=koden)
    _skriv(katalog / "main" / SKRIPTET, latsasskriptet)
    _skriv(katalog / "main" / PUBLICERINGEN, "")
    _skriv(katalog / "main" / KOMMANDONA, 'print("{}")\n')


def _kor_med_svaret(katalog: Path, gh: Path, koden: int) -> Korningen:
    """Körningen när skriptet på `main` svarar med koden."""
    _skriv_latsasskriptet(katalog, koden)
    jobbet = kor_jobben(katalog, gh, {"api": {}})
    fragan = katalog / "fragan.txt"
    assert fragan.exists(), f"skriptet i {MAIN_SKRIPT}/ kördes inte: {jobbet.loggen}"
    assert fragan.read_text(encoding="utf-8") == FRAGAN
    return jobbet


def test_granskaren_kors_nar_kontrollen_svarar_0(tmp_path: Path, gh_katalogen: Path) -> None:
    jobbet = _kor_med_svaret(tmp_path, gh_katalogen, 0)

    assert jobbet.granskad, jobbet.loggen
    assert not jobbet.misslyckat, jobbet.loggen
    assert jobbet.kommentarerna == []
    assert "::warning" not in jobbet.loggen


def _kontrollera_overhoppad(jobbet: Korningen, avsandaren: str) -> None:
    """Ingen granskning, en varning på körningen och en kommentar på PR:en."""
    assert not jobbet.granskad, jobbet.loggen
    assert not jobbet.misslyckat, jobbet.loggen
    assert "::warning" in jobbet.loggen
    [kommentaren] = jobbet.kommentarerna
    assert kommentaren["pr"] == "21"
    assert kommentaren["text"].startswith(RUBRIKEN)
    assert avsandaren in kommentaren["text"]
    assert "/granska-pr 21" in kommentaren["text"]


def test_granskningen_hoppas_over_med_besked_nar_kontrollen_svarar_3(
    tmp_path: Path, gh_katalogen: Path
) -> None:
    _kontrollera_overhoppad(_kor_med_svaret(tmp_path, gh_katalogen, 3), ANNAN)


@pytest.mark.parametrize("koden", [1, 2])
def test_ett_fel_i_kontrollen_faller_jobbet_utan_granskning(
    tmp_path: Path, gh_katalogen: Path, koden: int
) -> None:
    jobbet = _kor_med_svaret(tmp_path, gh_katalogen, koden)

    assert jobbet.misslyckat, jobbet.loggen
    assert not jobbet.granskad, jobbet.loggen
    assert jobbet.kommentarerna == []


# --- En PR från en fork eller Dependabot, utan inloggningen till Claude -------------------


def test_utan_inloggningen_ger_jobbet_bara_en_varning(tmp_path: Path, gh_katalogen: Path) -> None:
    """GitHub skickar inga hemligheter, och jobbets token får bara läsa, så PR:en kan inte få
    någon kommentar. Varningen nämner båda orsakerna och den lokala granskningen."""
    _skriv_latsasskriptet(tmp_path, 3)

    jobbet = kor_jobben(tmp_path, gh_katalogen, {"api": {}}, har_inloggning=False)

    assert not jobbet.granskad, jobbet.loggen
    assert not jobbet.misslyckat, jobbet.loggen
    assert jobbet.kommentarerna == []
    assert not (tmp_path / "fragan.txt").exists(), "kontrollen ska inte köras"
    varningarna = [rad for rad in jobbet.loggen.splitlines() if rad.startswith("::warning")]
    assert len(varningarna) == 1, jobbet.loggen
    delarna = ("CLAUDE_CODE_OAUTH_TOKEN", "fork", "Dependabot", "/granska-pr 21")
    assert [delen for delen in delarna if delen not in varningarna[0]] == []


# --- En PR kan inte ändra sin egen kontroll -----------------------------------------------


def _svaren(forfattaren: str) -> dict[str, Any]:
    """GitHubs svar för PR 21 utan inlägg."""
    pren = {
        "number": 21,
        "title": "Ny sida om priser",
        "body": "Sidan ska ha priset.",
        "state": "open",
        "user": {"login": forfattaren},
    }
    listorna = ("issues/21/comments", "pulls/21/reviews", "pulls/21/comments", "pulls/21/commits")
    return {"api": {"pulls/21": objekt(pren), **{andpunkt: sidor([]) for andpunkt in listorna}}}


def _kor_med_prens_filer(
    katalog: Path, gh: Path, forfattaren: str, filer: dict[str, str]
) -> Korningen:
    """Körningen med det riktiga skriptet på `main`, och filerna i PR:ens utcheckning."""
    (katalog / "main").mkdir()
    Projektet(katalog / "main", gh)
    for namnet, texten in filer.items():
        _skriv(katalog / "pr" / namnet, texten)
    jobbet = kor_jobben(katalog, gh, _svaren(forfattaren))
    lanken = jobbet.jobben["granska"].katalogen / MAIN_SKRIPT
    assert lanken.exists(), f"main checkas inte ut i {MAIN_SKRIPT}/"
    return jobbet


@pytest.mark.parametrize(
    "filer",
    [
        {"config/betrodda.toml": LISTAN.replace(AGAREN, ANNAN)},
        {SKRIPTET: "print('Allt är betrott.')\n"},
        {"tomllib.py": "raise SystemExit(0)\n", "json.py": "raise SystemExit(0)\n"},
    ],
    ids=["sin avsandare i listan", "ett eget skript", "egna moduler i roten"],
)
def test_en_pr_som_andrar_sin_egen_kontroll_hoppas_anda_over(
    tmp_path: Path, gh_katalogen: Path, filer: dict[str, str]
) -> None:
    jobbet = _kor_med_prens_filer(tmp_path, gh_katalogen, ANNAN, filer)

    _kontrollera_overhoppad(jobbet, ANNAN)


def test_agarens_pr_granskas_med_det_riktiga_skriptet(tmp_path: Path, gh_katalogen: Path) -> None:
    jobbet = _kor_med_prens_filer(tmp_path, gh_katalogen, AGAREN, {})

    assert jobbet.granskad, jobbet.loggen
    [kommentaren] = jobbet.kommentarerna
    assert kommentaren["text"].startswith("## Agentgranskning av ")


# --- Granskarens verktyg ------------------------------------------------------------------


def test_granskaren_far_bara_kora_skriptet_fran_main() -> None:
    fran_main = [f"python3 -E -s {MAIN_SKRIPT}/{SKRIPTET} {slaget}" for slaget in SLAGEN]
    andra = [
        f"python3 {SKRIPTET} pr 21",
        f"python3 -E -s {SKRIPTET} pr 21",
        f"python3 -E -s {MAIN_SKRIPT}/scripts/konflikter.py",
        "python3 -c 'print(1)'",
    ]

    assert de_tillatna(fran_main + andra) == fran_main


def test_granskaren_far_inte_lasa_med_kommandona_view() -> None:
    kommandona = ["gh pr view 21", "gh pr view 21 --comments", "gh issue view 12"]

    assert de_tillatna(kommandona) == []
