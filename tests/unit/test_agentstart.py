"""Starten av en autonom session: versionen av nono, utloggningen ur 1Password och PATH utan
ägarens Claude-katalog (beslut R6).

`agent/start.sh` körs här utanför sandlådan i en temporär hemkatalog, med en klon som bara
har det starten läser (`agent/` och profilens skript), en worktree till ett litet
repo och falska `nono` och `op` först i PATH. De falska programmen skriver sina argument i en
logg, den falska `nono` också sin PATH, och `nono --version` svarar med versionen i
`FALSK_NONO_VERSION`, i samma form som nono själv (`nono 0.84.0`).
Med `AGENT_FRAN_KLONEN=1` hämtar starten inte `main`. Klonens `agent/projekt.json` är mallens,
med exempelprojektets app, och katalogerna heter efter projektets namn.

Starten anropar tolken med den fasta sökvägen `/opt/homebrew/bin/python` följt av versionen i
klonens `.python-version`, och `-E -s` (beslut R1 punkt 4). Den finns inte i CI, så proven kör
klonens kopia av `agent/start.sh`, där `/opt/homebrew/bin/python` är bytt mot `python` i en
katalog med en falsk tolk, som skriver sina argument i loggen och kör provets egen Python.
Tolken heter `python` följt av versionen i klonens fil, så proven visar att starten följer
filen.

Den lägsta och den prövade versionen av nono är 0.84.0 (beslut R6): en äldre
nono stoppar starten med ett fel innan sessionen startar, och en nyare ger en varning.
"""

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from pythonversionen import (
    FELAKTIGA,
    FILNAMN,
    GILTIGA_FORMAT,
    GILTIGA_RATTELSEDELAR,
    HOMEBREWS_PYTHON,
    RATTELSEDELAR,
    RATTELSEDELARNAS_FORMAT,
    brew_uppmaningarna,
    felaktigt_innehall,
    med_rattelse,
    naiva_tolkar,
    namner_tolken,
    nasta_version,
    skriv_versionen,
    version,
)

ROT = Path(__file__).resolve().parents[2]
STARTEN = ROT / "agent" / "start.sh"
NAMN = json.loads((ROT / "agent" / "projekt.json").read_text(encoding="utf-8"))["namn"]
APPEN = {
    "namn": "exempel-agent",
    "app_id": "1000",
    "installation_id": "2000",
    "anvandar_id": "3000",
}
LAGSTA = "0.84.0"

FALSK_NONO = """#!/bin/sh
if [ "$1" = "--version" ]; then
  echo "nono ${FALSK_NONO_VERSION}"
  exit 0
fi
echo "nono $*" >>"${FALSK_LOGG}"
echo "PATH=${PATH}" >>"${FALSK_LOGG}"
"""

FALSK_OP = """#!/bin/sh
echo "op $*" >>"${FALSK_LOGG}"
"""

FALSK_TOLK = """#!/bin/sh
echo "tolk $*" >>"${{FALSK_LOGG}}"
exec "{python}" "$@"
"""

INSTALLNINGAR = "AGENT_NYCKEL=op://agent/nyckel\nAGENT_CLAUDE_TOKEN=op://agent/claude\n"

GIT_MILJO = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}


@dataclass(frozen=True)
class Starten:
    """Hemkatalogen, worktreen och loggen för en start."""

    hem: Path
    worktree: Path
    bin: Path
    logg: Path
    tolk: Path


def _skriv_programmet(fil: Path, text: str) -> None:
    fil.parent.mkdir(parents=True, exist_ok=True)
    fil.write_text(text, encoding="utf-8")
    fil.chmod(0o755)


def _git(katalog: Path, hem: Path, *argument: str) -> None:
    miljo = {"PATH": os.environ["PATH"], "HOME": str(hem), **GIT_MILJO}
    subprocess.run(["git", *argument], cwd=katalog, env=miljo, check=True, capture_output=True)


def _klonen(hem: Path) -> Path:
    return hem / ".local" / "share" / f"{NAMN}-agent" / "regler"


def _byt_tolken(hem: Path, katalog: Path) -> None:
    """Klonens `agent/start.sh` med tolkarna i `katalog` i stället för Homebrews."""
    texten = STARTEN.read_text(encoding="utf-8").replace(HOMEBREWS_PYTHON, f"{katalog}/python")
    (_klonen(hem) / "agent" / "start.sh").write_text(texten, encoding="utf-8")


def _skriv_klonens_projekt(hem: Path, app: dict[str, str]) -> None:
    installningen = json.loads((ROT / "agent" / "projekt.json").read_text(encoding="utf-8"))
    installningen["app"] = app
    fil = _klonen(hem) / "agent" / "projekt.json"
    fil.write_text(json.dumps(installningen), encoding="utf-8")


def _skapa_hemmet(hem: Path) -> None:
    """Gits inställning som starten kräver, inställningsfilen och klonen."""
    hem.mkdir()
    (hem / ".gitconfig").write_text("[safe]\n\tbareRepository = explicit\n", encoding="utf-8")
    installningar = hem / ".config" / f"{NAMN}-agent" / "installningar"
    installningar.parent.mkdir(parents=True)
    installningar.write_text(INSTALLNINGAR, encoding="utf-8")
    klonen = _klonen(hem)
    shutil.copytree(ROT / "agent", klonen / "agent")
    shutil.copy(ROT / FILNAMN, klonen / FILNAMN)
    _skriv_klonens_projekt(hem, APPEN)
    (klonen / "scripts").mkdir()
    for skriptet in ("agentprofil.py", "agentprojekt.py", "agentskyddat.py"):
        shutil.copy(ROT / "scripts" / skriptet, klonen / "scripts" / skriptet)


def _skapa_worktreen(katalog: Path, hem: Path) -> Path:
    """Ett repo med en commit och en adress till origin, och en worktree till det."""
    repo = katalog / "repo"
    repo.mkdir()
    _git(repo, hem, "init", "--quiet")
    _git(repo, hem, "remote", "add", "origin", "https://github.com/exempel/repo.git")
    _git(repo, hem, "commit", "--quiet", "--allow-empty", "--message", "feat: start")
    worktree = katalog / "worktree"
    _git(repo, hem, "worktree", "add", "--quiet", "-b", "gren", str(worktree))
    return worktree


@pytest.fixture
def starten(tmp_path: Path) -> Starten:
    hem = tmp_path / "hem"
    _skapa_hemmet(hem)
    bin_ = tmp_path / "bin"
    _skriv_programmet(bin_ / "nono", FALSK_NONO)
    _skriv_programmet(bin_ / "op", FALSK_OP)
    tolk = tmp_path / "tolk"
    _skriv_tolken(tolk / f"python{version()}")
    _byt_tolken(hem, tolk)
    worktree = _skapa_worktreen(tmp_path, hem)
    return Starten(hem=hem, worktree=worktree, bin=bin_, logg=tmp_path / "anrop.log", tolk=tolk)


def _skriv_tolken(fil: Path) -> None:
    _skriv_programmet(fil, FALSK_TOLK.format(python=sys.executable))


def _vanliga_kataloger(starten: Starten) -> list[str]:
    """PATH i starten: de falska programmen, git och systemets kataloger."""
    git = Path(shutil.which("git") or "/usr/bin/git").parent
    return [str(starten.bin), str(git), "/usr/bin", "/bin"]


def _miljon(starten: Starten, nono_version: str, kataloger: list[str]) -> dict[str, str]:
    return {
        "PATH": ":".join(kataloger),
        "HOME": str(starten.hem),
        "AGENT_FRAN_KLONEN": "1",
        "AGENT_TJANSTEKONTO_TOKEN": "falsk-token",
        "FALSK_NONO_VERSION": nono_version,
        "FALSK_LOGG": str(starten.logg),
        **GIT_MILJO,
    }


def _starta(
    starten: Starten, nono_version: str = LAGSTA, kataloger: list[str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "/bin/bash",
            str(_klonen(starten.hem) / "agent" / "start.sh"),
            "--tjanstekonto-ur-miljon",
            str(starten.worktree),
        ],
        env=_miljon(starten, nono_version, kataloger or _vanliga_kataloger(starten)),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _anropen(starten: Starten) -> list[str]:
    if not starten.logg.exists():
        return []
    return starten.logg.read_text(encoding="utf-8").splitlines()


def _sessionen_startade(starten: Starten) -> bool:
    return any(anrop.startswith("nono run") for anrop in _anropen(starten))


def _varningarna(resultat: subprocess.CompletedProcess[str]) -> list[str]:
    return [rad for rad in resultat.stderr.splitlines() if "varning" in rad.lower()]


def test_starten_med_den_provade_nono_startar_sessionen_utan_varning(
    starten: Starten,
) -> None:
    resultat = _starta(starten, LAGSTA)

    assert resultat.returncode == 0, resultat.stderr
    assert _sessionen_startade(starten), resultat.stderr
    assert not _varningarna(resultat), resultat.stderr


@pytest.mark.parametrize("versionen", ["0.83.0", "0.9.0", "0.79.12"])
def test_en_aldre_nono_stoppar_starten_innan_sessionen_startar(
    versionen: str, starten: Starten
) -> None:
    """0.9.0 är äldre än 0.84.0, fast texten sorteras efter den."""
    resultat = _starta(starten, versionen)

    assert resultat.returncode != 0, resultat.stderr
    assert not _sessionen_startade(starten), _anropen(starten)
    assert versionen in resultat.stderr, resultat.stderr
    assert LAGSTA in resultat.stderr, resultat.stderr


@pytest.mark.parametrize("versionen", ["0.85.0", "0.84.10", "1.0.0"])
def test_en_nyare_nono_ger_en_varning_och_startar_sessionen(
    versionen: str, starten: Starten
) -> None:
    """Ägaren vet då att skydden bör prövas igen med den nya versionen (beslut R6)."""
    resultat = _starta(starten, versionen)

    assert resultat.returncode == 0, resultat.stderr
    assert _sessionen_startade(starten), resultat.stderr
    assert any(versionen in rad for rad in _varningarna(resultat)), resultat.stderr


def test_starten_loggar_ut_alla_konton_ur_1password(starten: Starten) -> None:
    """med flera inloggade konton loggar `op signout` bara ut ett."""
    resultat = _starta(starten)

    assert resultat.returncode == 0, resultat.stderr
    assert "op signout --all" in _anropen(starten), _anropen(starten)


def _path_som_nono_fick(starten: Starten) -> list[str]:
    raderna = [anrop for anrop in _anropen(starten) if anrop.startswith("PATH=")]
    assert raderna, _anropen(starten)
    return raderna[-1].removeprefix("PATH=").split(":")


def _med_claude_kataloger(starten: Starten) -> list[str]:
    """Ägarens rm-skydd först i PATH, som i terminalen som startar sessionen, och en till
    katalog under `~/.claude/` mitt i."""
    claude = starten.hem / ".claude"
    vanliga = _vanliga_kataloger(starten)
    return [
        str(claude / "rm-guard" / "abc123"),
        *vanliga[:2],
        str(claude / "bin"),
        *vanliga[2:],
    ]


def test_nono_far_path_utan_katalogerna_under_claude_i_hemmet(starten: Starten) -> None:
    """sandlådan nekar att köra ägarens rm-skydd i `~/.claude` (beslut R6)."""
    resultat = _starta(starten, kataloger=_med_claude_kataloger(starten))

    assert resultat.returncode == 0, resultat.stderr
    claude = f"{starten.hem}/.claude/"
    assert not [k for k in _path_som_nono_fick(starten) if k.startswith(claude)], _anropen(starten)


def test_nono_far_ovriga_kataloger_i_path_i_samma_ordning(starten: Starten) -> None:
    resultat = _starta(starten, kataloger=_med_claude_kataloger(starten))

    assert resultat.returncode == 0, resultat.stderr
    assert _path_som_nono_fick(starten) == _vanliga_kataloger(starten), _anropen(starten)


def test_sessionens_git_identitet_ar_projektets_app(starten: Starten) -> None:
    resultat = _starta(starten)

    assert resultat.returncode == 0, resultat.stderr
    sessioner = starten.hem / ".local" / "state" / f"{NAMN}-agent" / "sessioner"
    gitconfig = next(sessioner.glob("*/delat/gitconfig")).read_text(encoding="utf-8")
    assert "\tname = exempel-agent[bot]\n" in gitconfig
    assert "\temail = 3000+exempel-agent[bot]@users.noreply.github.com\n" in gitconfig


def test_utan_appen_i_installningen_startar_ingen_session(starten: Starten) -> None:
    _skriv_klonens_projekt(starten.hem, {})

    resultat = _starta(starten)

    assert resultat.returncode != 0
    assert not _sessionen_startade(starten), _anropen(starten)
    assert "anvandar_id" in resultat.stderr, resultat.stderr


# --- Den fasta tolken (beslut R1) ----------------------------------------------------------


def _tolkens_anrop(starten: Starten) -> list[str]:
    return [anrop for anrop in _anropen(starten) if anrop.startswith("tolk ")]


def _skripten_som_tolken_korde(starten: Starten) -> set[str]:
    return {Path(anrop.split()[3]).name for anrop in _tolkens_anrop(starten)}


def test_starten_kor_skripten_med_den_fasta_tolken_och_e_s(starten: Starten) -> None:
    """`-E -s` gör att PATH och miljövariabler inte kan byta tolk."""
    resultat = _starta(starten)

    assert resultat.returncode == 0, resultat.stderr
    anropen = _tolkens_anrop(starten)
    assert anropen, _anropen(starten)
    assert all(anrop.startswith("tolk -E -s ") for anrop in anropen), anropen
    assert _skripten_som_tolken_korde(starten) == {"agentprojekt.py", "agentprofil.py"}, anropen


@pytest.mark.parametrize("rattelse", GILTIGA_RATTELSEDELAR, ids=GILTIGA_FORMAT)
def test_utan_den_fasta_tolken_avbryter_starten(
    rattelse: str, starten: Starten, tmp_path: Path
) -> None:
    """Felet nämner tolkens hela sökväg och `brew install python@3.NN`, också när klonens fil
    har en rättelsedel (issue #19, beslut R1 punkt 4)."""
    skriv_versionen(_klonen(starten.hem), med_rattelse(version(), rattelse))
    _byt_tolken(starten.hem, tmp_path / "saknas")

    resultat = _starta(starten)

    assert resultat.returncode != 0, resultat.stderr
    assert not _sessionen_startade(starten), _anropen(starten)
    assert namner_tolken(resultat.stderr, f"{tmp_path}/saknas/python{version()}"), resultat.stderr
    assert brew_uppmaningarna(resultat.stderr) == [version()], resultat.stderr


# --- Tolkens version står i klonens .python-version (beslut R1 punkt 4, issue #21) ----------


def _bara_tolken(starten: Starten, fil: Path) -> None:
    """Den falska tolken bara i `fil`, ingen annanstans i katalogen för tolkarna."""
    shutil.rmtree(starten.tolk)
    starten.tolk.mkdir()
    _skriv_tolken(fil)


def test_starten_kor_tolken_for_versionen_i_klonens_pythonversionsfil(starten: Starten) -> None:
    """Ett byte till en nyare Python är att ändra filen (beslut R1 punkt 4)."""
    nasta = nasta_version()
    skriv_versionen(_klonen(starten.hem), nasta)
    _bara_tolken(starten, starten.tolk / f"python{nasta}")

    resultat = _starta(starten)

    assert resultat.returncode == 0, resultat.stderr
    assert _sessionen_startade(starten), resultat.stderr
    assert _tolkens_anrop(starten), _anropen(starten)


@pytest.mark.parametrize("rattelse", RATTELSEDELAR, ids=RATTELSEDELARNAS_FORMAT)
def test_starten_kor_tolken_for_3_nn_nar_klonens_fil_har_en_rattelsedel(
    rattelse: str, starten: Starten
) -> None:
    """Med `3.NN.N` används bara `3.NN` i sökvägen (beslut R1 punkt 4)."""
    nasta = nasta_version()
    skriv_versionen(_klonen(starten.hem), med_rattelse(nasta, rattelse))
    _bara_tolken(starten, starten.tolk / f"python{nasta}")

    resultat = _starta(starten)

    assert resultat.returncode == 0, resultat.stderr
    assert _sessionen_startade(starten), resultat.stderr
    assert _tolkens_anrop(starten), _anropen(starten)


def test_starten_avbryter_nar_tolken_for_filens_version_saknas(starten: Starten) -> None:
    """Tolken för repots version finns, men klonens fil säger en annan."""
    skriv_versionen(_klonen(starten.hem), nasta_version())

    resultat = _starta(starten)

    assert resultat.returncode != 0, resultat.stderr
    assert not _sessionen_startade(starten), _anropen(starten)
    assert not _tolkens_anrop(starten), _anropen(starten)


@pytest.mark.parametrize("fall", FELAKTIGA)
def test_en_felaktig_pythonversionsfil_stoppar_starten_innan_tolken_kors(
    fall: str, starten: Starten
) -> None:
    """Den falska tolken ligger där filens innehåll hade pekat utan formatkontrollen eller med
    en för slapp, så att provet visar att filen inte kan peka tolken någon annanstans."""
    innehall = felaktigt_innehall(fall)
    skriv_versionen(_klonen(starten.hem), innehall)
    shutil.rmtree(starten.tolk)
    for tolken in naiva_tolkar(starten.tolk, innehall):
        _skriv_tolken(tolken)

    resultat = _starta(starten)

    assert resultat.returncode != 0, resultat.stderr
    assert not _sessionen_startade(starten), _anropen(starten)
    assert not _tolkens_anrop(starten), _anropen(starten)


# --- Kontrollen av eget repo och undermoduler (issue #28) ----------------------------------


FALSK_GIT = """#!/bin/sh
case " $* " in
*" ls-files "*)
  {ls_files}
  ;;
esac
exec "{git}" "$@"
"""

UNDERMODULEN = f"160000 {'a' * 40} 0\tundermodul\n"
VANLIGA_FILER = "".join(
    f"100644 {'b' * 40} 0\tvanlig/{nummer:05d}.txt\n" for nummer in range(20000)
)


def _med_falsk_git(starten: Starten, ls_files: str) -> None:
    """En git först i PATH som kör `ls_files` för `git ls-files` och annars riktiga git."""
    git = shutil.which("git") or "/usr/bin/git"
    _skriv_programmet(starten.bin / "git", FALSK_GIT.format(ls_files=ls_files, git=git))


def _startens_fel(resultat: subprocess.CompletedProcess[str]) -> list[str]:
    return [rad for rad in resultat.stderr.splitlines() if rad.startswith("start: ")]


def test_ett_eget_repo_i_worktreen_stoppar_starten_innan_sessionen_startar(
    starten: Starten,
) -> None:
    (starten.worktree / "katalog" / ".git").mkdir(parents=True)

    resultat = _starta(starten)

    assert resultat.returncode != 0, resultat.stderr
    assert not _sessionen_startade(starten), _anropen(starten)
    assert any("eget repo" in rad for rad in _startens_fel(resultat)), resultat.stderr


@pytest.mark.parametrize(
    "indexet",
    [UNDERMODULEN + VANLIGA_FILER, VANLIGA_FILER + UNDERMODULEN],
    ids=["forst", "efter_vanliga_filer"],
)
def test_en_undermodul_i_worktreen_stoppar_starten_innan_sessionen_startar(
    indexet: str, starten: Starten, tmp_path: Path
) -> None:
    """Undermodulen hittas var den än står i listan. Fallet med den först prövar pipefail-racet
    enligt SC2337 (issue #28)."""
    listan = tmp_path / "ls-files.txt"
    listan.write_text(indexet, encoding="utf-8")
    _med_falsk_git(starten, f'exec cat "{listan}"')

    resultat = _starta(starten)

    assert resultat.returncode != 0, resultat.stderr
    assert not _sessionen_startade(starten), _anropen(starten)
    assert any("undermodul" in rad for rad in _startens_fel(resultat)), resultat.stderr


def test_starten_avbryter_nar_git_ls_files_misslyckas(starten: Starten) -> None:
    """Utan svar från git är kontrollen av undermoduler inte gjord (issue #28)."""
    _med_falsk_git(starten, "echo 'fatal: falskt fel' >&2; exit 128")

    resultat = _starta(starten)

    assert resultat.returncode != 0, resultat.stderr
    assert not _sessionen_startade(starten), _anropen(starten)
    assert any("worktreens index" in rad for rad in _startens_fel(resultat)), resultat.stderr


def test_starten_avbryter_nar_find_misslyckas(starten: Starten) -> None:
    """Felkoden från find når starten, som avbryter med ett eget fel (issue #31)."""
    _skriv_programmet(starten.bin / "find", "#!/bin/sh\necho 'find: falskt fel' >&2\nexit 1\n")

    resultat = _starta(starten)

    assert resultat.returncode != 0, resultat.stderr
    assert not _sessionen_startade(starten), _anropen(starten)
    assert any("söka igenom worktreen" in rad for rad in _startens_fel(resultat)), resultat.stderr


@pytest.fixture
def olasbar_katalog(starten: Starten) -> Iterator[Path]:
    """En katalog i worktreen utan rättigheter. De återställs, så att pytest kan städa."""
    katalogen = starten.worktree / "olasbar"
    katalogen.mkdir()
    katalogen.chmod(0o000)
    yield katalogen
    katalogen.chmod(0o700)


@pytest.mark.skipif(os.geteuid() == 0, reason="root kan läsa katalogen")
@pytest.mark.usefixtures("olasbar_katalog")
def test_starten_avbryter_nar_en_katalog_i_worktreen_inte_gar_att_lasa(starten: Starten) -> None:
    """Det riktiga find ger en felkod för en oläsbar katalog, och starten avbryter (issue #31)."""
    resultat = _starta(starten)

    assert resultat.returncode != 0, resultat.stderr
    assert not _sessionen_startade(starten), _anropen(starten)
    assert any("söka igenom worktreen" in rad for rad in _startens_fel(resultat)), resultat.stderr
