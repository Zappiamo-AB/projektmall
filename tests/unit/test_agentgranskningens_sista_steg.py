"""Stegen efter granskaren i agentgranskningen (beslut R9 punkt 7, #70 och #67).

Granskarens kommandon visas i loggen med skriptet från `main`, och etiketten `granska-igen` tas
bort när PR:ens gren finns i samma repo. Jobben körs på låtsas (`granskningsflodet.py`), och
kontrollen av avsändarna svarar alltid att PR:en ska granskas. Skriptets utskrift prövas i
`test_granskarens_kommandon.py`.
"""

import shutil
from pathlib import Path

import pytest
from arbetsflodet import ROT, granskarens_steg
from granskningsflodet import Korningen, Laget, kor_laget
from lasgh import skriv_gh

SKRIPTET = "scripts/granskarens_kommandon.py"
KONTROLLEN = "scripts/betrodd_text.py"
PUBLICERINGEN = "scripts/publicera_granskning.py"
ETIKETTEN = "granska-igen"
BORTTAGEN = [{"pr": "21", "etiketten": ETIKETTEN}]
UTSKRIFTEN = """\
[{"type": "assistant", "message": {"content": [
  {"type": "tool_use", "id": "a", "name": "Bash", "input": {"command": "gh pr diff 21"}}]}},
 {"type": "result", "permission_denials": [],
  "structured_output": {"sammanfattning": "Inga fynd.", "radkommentarer": []}}]
"""

# Skriver ut vems skript det är och innehållet i filen det fick. Med --svaret, som i steget
# `svaret`, skrivs bara ett svar.
LATSASSKRIPTET = """\
import sys
from pathlib import Path

if sys.argv[1] == "--svaret":
    print("{{}}")
    sys.exit(0)
print("skriptet från {vem}:", Path(sys.argv[1]).read_text(encoding="utf-8"))
sys.exit({koden})
"""
FRAN_MAIN = "skriptet från main: utskriften"


@pytest.fixture(scope="module")
def gh_katalogen(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return skriv_gh(tmp_path_factory.mktemp("gh"))


def _skriv(fil: Path, texten: str) -> None:
    fil.parent.mkdir(parents=True, exist_ok=True)
    fil.write_text(texten, encoding="utf-8")


def _kor(katalog: Path, gh: Path, laget: Laget, koden: int = 0) -> Korningen:
    """Körningen med låtsasskript på `main`. Det som visar kommandona slutar med koden."""
    _skriv(katalog / "main" / KONTROLLEN, "")
    _skriv(katalog / "main" / PUBLICERINGEN, "")
    _skriv(katalog / "main" / SKRIPTET, LATSASSKRIPTET.format(vem="main", koden=koden))
    return kor_laget(katalog, gh, {"api": {}}, laget)


# --- Granskarens kommandon ------------------------------------------------------------


def test_kommandona_visas_med_skriptet_fran_main(tmp_path: Path, gh_katalogen: Path) -> None:
    """PR:en har ett eget skript med samma namn, och det körs inte."""
    _skriv(tmp_path / "pr" / SKRIPTET, LATSASSKRIPTET.format(vem="PR:en", koden=0))

    jobbet = _kor(tmp_path, gh_katalogen, Laget(utskriften="utskriften"))

    assert jobbet.loggen.count(FRAN_MAIN) == 1, jobbet.loggen
    assert "skriptet från PR:en" not in jobbet.loggen
    assert not jobbet.misslyckat, jobbet.loggen


def test_kommandona_visas_nar_granskaren_har_misslyckats(
    tmp_path: Path, gh_katalogen: Path
) -> None:
    laget = Laget(utskriften="utskriften", granskaren_lyckas=False)

    jobbet = _kor(tmp_path, gh_katalogen, laget)

    assert FRAN_MAIN in jobbet.loggen, jobbet.loggen
    assert jobbet.misslyckat, "jobbet ska vara rött när granskaren har misslyckats"


@pytest.mark.parametrize("granskaren_lyckas", [True, False])
def test_utan_fil_visas_inga_kommandon(
    tmp_path: Path, gh_katalogen: Path, granskaren_lyckas: bool
) -> None:
    laget = Laget(utskriften="", granskaren_lyckas=granskaren_lyckas)

    jobbet = _kor(tmp_path, gh_katalogen, laget)

    assert jobbet.granskad, jobbet.loggen
    assert "skriptet från" not in jobbet.loggen
    assert "Traceback" not in jobbet.loggen


def test_ett_fel_i_visningen_faller_inte_jobbet(tmp_path: Path, gh_katalogen: Path) -> None:
    laget = Laget(utskriften="utskriften", etiketten=ETIKETTEN)

    jobbet = _kor(tmp_path, gh_katalogen, laget, koden=1)

    assert FRAN_MAIN in jobbet.loggen, jobbet.loggen
    assert not jobbet.misslyckat, jobbet.loggen
    assert jobbet.borttagna_etiketter == BORTTAGEN


def test_kommandona_visas_med_det_riktiga_skriptet(tmp_path: Path, gh_katalogen: Path) -> None:
    shutil.copytree(ROT / "scripts", tmp_path / "main/scripts")
    _skriv(tmp_path / "main" / KONTROLLEN, "")

    jobbet = kor_laget(tmp_path, gh_katalogen, {"api": {}}, Laget(utskriften=UTSKRIFTEN))

    raderna = jobbet.loggen.splitlines()
    assert "använt: Bash gh pr diff 21" in raderna, jobbet.loggen
    assert "Använda: 1. Nekade: 0." in raderna


def test_en_modul_i_skriptets_katalog_lases_inte_in(tmp_path: Path, gh_katalogen: Path) -> None:
    """En fil med samma namn som en modul i standardbiblioteket som skriptet importerar."""
    shutil.copytree(ROT / "scripts", tmp_path / "main/scripts")
    _skriv(tmp_path / "main" / KONTROLLEN, "")
    _skriv(tmp_path / "main/scripts/json.py", 'print("den inlagda modulen lästes in")\n')

    jobbet = kor_laget(tmp_path, gh_katalogen, {"api": {}}, Laget(utskriften=UTSKRIFTEN))

    # Bara granskarens jobb: nästa jobb checkar ut `main` på nytt, utan filen.
    loggen = jobbet.jobben["granska"].loggen
    assert "den inlagda modulen lästes in" not in loggen, loggen
    assert "använt: Bash gh pr diff 21" in loggen.splitlines(), loggen


def test_actionens_egna_utskrifter_anvands_inte() -> None:
    """Båda visar också verktygens svar."""
    installningarna = granskarens_steg()["with"]

    assert {"show_full_output", "display_report"} & set(installningarna) == set()


# --- Etiketten granska-igen -----------------------------------------------------------


@pytest.mark.parametrize("granskaren_lyckas", [True, False])
def test_etiketten_tas_bort_nar_prens_gren_finns_i_samma_repo(
    tmp_path: Path, gh_katalogen: Path, granskaren_lyckas: bool
) -> None:
    laget = Laget(etiketten=ETIKETTEN, granskaren_lyckas=granskaren_lyckas)

    jobbet = _kor(tmp_path, gh_katalogen, laget)

    assert jobbet.borttagna_etiketter == BORTTAGEN


def test_etiketten_ligger_kvar_pa_en_pr_fran_en_fork(tmp_path: Path, gh_katalogen: Path) -> None:
    """Token får bara läsa, så ett försök att ta bort etiketten gör jobbet rött."""
    laget = Laget(etiketten=ETIKETTEN, har_inloggning=False, fran_fork=True)

    jobbet = _kor(tmp_path, gh_katalogen, laget)

    assert not jobbet.misslyckat, jobbet.loggen
    assert jobbet.borttagna_etiketter == []
    assert "::warning" in jobbet.loggen
    assert not jobbet.granskad
