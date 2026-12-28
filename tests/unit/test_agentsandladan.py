"""Det första kommandot i sandlådan, `agent/i_sandladan.sh`, och den fasta tolken (beslut R1).

Skriptet anropar `scripts/agentskydd.py` med `/opt/homebrew/bin/python` följt av versionen i
klonens `.python-version`, och `-E -s` (beslut R1 punkt 4). Den tolken finns inte i CI, så
proven kör en kopia av skriptet i en temporär klon, där `/opt/homebrew/bin/python` är bytt mot
`python` i en katalog med en falsk tolk, som skriver sina argument i en logg och kör provets
egen Python. En falsk `claude` först i PATH skriver sina argument i samma logg.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest
from pythonversionen import (
    FELAKTIGA,
    FILNAMN,
    GILTIGA_FORMAT,
    GILTIGA_RATTELSEDELAR,
    HOMEBREWS_PYTHON,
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
SKRIPTET = ROT / "agent" / "i_sandladan.sh"

FALSK_TOLK = """#!/bin/sh
echo "tolk $*" >>"${{FALSK_LOGG}}"
exec "{python}" "$@"
"""

FALSK_CLAUDE = """#!/bin/sh
echo "claude $*" >>"${FALSK_LOGG}"
"""

GIT_MILJO = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}


@dataclass(frozen=True)
class Sandladan:
    """Klonen, worktreen, sessionens katalog och loggen för en körning."""

    klon: Path
    worktree: Path
    session: Path
    bin: Path
    logg: Path
    tolk: Path


def _skriv_programmet(fil: Path, text: str) -> None:
    fil.parent.mkdir(parents=True, exist_ok=True)
    fil.write_text(text, encoding="utf-8")
    fil.chmod(0o755)


def _git(katalog: Path, *argument: str) -> None:
    miljo = {"PATH": os.environ["PATH"], "HOME": str(katalog), **GIT_MILJO}
    subprocess.run(["git", *argument], cwd=katalog, env=miljo, check=True, capture_output=True)


def _skapa_worktreen(katalog: Path) -> Path:
    repo = katalog / "repo"
    repo.mkdir()
    _git(repo, "init", "--quiet")
    _git(repo, "commit", "--quiet", "--allow-empty", "--message", "feat: start")
    worktree = katalog / "worktree"
    _git(repo, "worktree", "add", "--quiet", "-b", "gren", str(worktree))
    return worktree


def _skapa_klonen(klon: Path) -> None:
    shutil.copytree(ROT / "agent", klon / "agent")
    shutil.copytree(ROT / "scripts", klon / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROT / FILNAMN, klon / FILNAMN)


def _byt_tolken(klon: Path, katalog: Path) -> None:
    """Klonens `agent/i_sandladan.sh` med tolkarna i `katalog` i stället för Homebrews."""
    texten = SKRIPTET.read_text(encoding="utf-8").replace(HOMEBREWS_PYTHON, f"{katalog}/python")
    (klon / "agent" / "i_sandladan.sh").write_text(texten, encoding="utf-8")


def _skriv_tolken(fil: Path) -> None:
    _skriv_programmet(fil, FALSK_TOLK.format(python=sys.executable))


@pytest.fixture
def sandladan(tmp_path: Path) -> Sandladan:
    rot = tmp_path.resolve()
    klon = rot / "regler"
    _skapa_klonen(klon)
    tolk = rot / "tolk"
    _skriv_tolken(tolk / f"python{version()}")
    _byt_tolken(klon, tolk)
    bin_ = rot / "bin"
    _skriv_programmet(bin_ / "claude", FALSK_CLAUDE)
    return Sandladan(
        klon=klon,
        worktree=_skapa_worktreen(rot),
        session=rot / "hem" / "session",
        bin=bin_,
        logg=rot / "anrop.log",
        tolk=tolk,
    )


def _kor(sandladan: Sandladan) -> subprocess.CompletedProcess[str]:
    git = Path(shutil.which("git") or "/usr/bin/git").parent
    miljo = {
        "PATH": f"{sandladan.bin}:{git}:/usr/bin:/bin",
        "HOME": str(sandladan.session.parent),
        "CLAUDE_CONFIG_DIR": str(sandladan.session / "claude"),
        "FALSK_LOGG": str(sandladan.logg),
        **GIT_MILJO,
    }
    return subprocess.run(
        ["/bin/sh", str(sandladan.klon / "agent" / "i_sandladan.sh"), "uppgiften"],
        cwd=sandladan.worktree,
        env=miljo,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _anropen(sandladan: Sandladan) -> list[str]:
    if not sandladan.logg.exists():
        return []
    return sandladan.logg.read_text(encoding="utf-8").splitlines()


def _claude_startade(sandladan: Sandladan) -> bool:
    return any(anrop.startswith("claude ") for anrop in _anropen(sandladan))


def _tolkens_kommandon(sandladan: Sandladan) -> list[str]:
    """Kommandot till `agentskydd.py` i varje anrop av tolken."""
    anropen = [anrop for anrop in _anropen(sandladan) if anrop.startswith("tolk ")]
    assert all(anrop.startswith("tolk -E -s ") for anrop in anropen), anropen
    return [anrop.split()[4] for anrop in anropen]


def test_skydden_kopplas_in_med_den_fasta_tolken_och_e_s(sandladan: Sandladan) -> None:
    resultat = _kor(sandladan)

    assert resultat.returncode == 0, resultat.stderr
    assert _claude_startade(sandladan), _anropen(sandladan)
    assert _tolkens_kommandon(sandladan) == ["installningar", "betrodda"], _anropen(sandladan)


@pytest.mark.parametrize("rattelse", GILTIGA_RATTELSEDELAR, ids=GILTIGA_FORMAT)
def test_utan_den_fasta_tolken_startar_inte_claude(
    rattelse: str, sandladan: Sandladan, tmp_path: Path
) -> None:
    """Felet nämner tolkens hela sökväg och samma `brew install python@3.NN` som starten, också
    när klonens fil har en rättelsedel (issue #19, beslut R1 punkt 4)."""
    skriv_versionen(sandladan.klon, med_rattelse(version(), rattelse))
    _byt_tolken(sandladan.klon, tmp_path / "saknas")

    resultat = _kor(sandladan)

    assert resultat.returncode != 0, resultat.stderr
    assert not _claude_startade(sandladan), _anropen(sandladan)
    assert namner_tolken(resultat.stderr, f"{tmp_path}/saknas/python{version()}"), resultat.stderr
    assert brew_uppmaningarna(resultat.stderr) == [version()], resultat.stderr


# --- Tolkens version står i klonens .python-version (beslut R1 punkt 4, issue #21) ----------


def _hookarnas_tolkar(sandladan: Sandladan) -> set[str]:
    """Tolken i hookkommandona i inställningarna som claude fick med `--settings`."""
    (anrop,) = [rad for rad in _anropen(sandladan) if rad.startswith("claude ")]
    installningar = json.loads(anrop.split(" --settings ", 1)[1].split(" --strict-mcp-config")[0])
    kommandon = [
        hook["command"]
        for grupper in installningar["hooks"].values()
        for grupp in grupper
        for hook in grupp["hooks"]
    ]
    return {shlex.split(kommando)[0] for kommando in kommandon}


@pytest.mark.parametrize("rattelse", GILTIGA_RATTELSEDELAR, ids=GILTIGA_FORMAT)
def test_skydden_och_hookarna_foljer_versionen_i_klonens_pythonversionsfil(
    rattelse: str, sandladan: Sandladan
) -> None:
    """Ett byte till en nyare Python är att ändra filen, och med `3.NN.N` används bara `3.NN`
    i sökvägen (beslut R1 punkt 4)."""
    nasta = nasta_version()
    skriv_versionen(sandladan.klon, med_rattelse(nasta, rattelse))
    shutil.rmtree(sandladan.tolk)
    _skriv_tolken(sandladan.tolk / f"python{nasta}")

    resultat = _kor(sandladan)

    assert resultat.returncode == 0, resultat.stderr
    assert _tolkens_kommandon(sandladan) == ["installningar", "betrodda"], _anropen(sandladan)
    assert _hookarnas_tolkar(sandladan) == {f"{HOMEBREWS_PYTHON}{nasta}"}, _anropen(sandladan)


@pytest.mark.parametrize("fall", FELAKTIGA)
def test_en_felaktig_pythonversionsfil_startar_inte_claude(fall: str, sandladan: Sandladan) -> None:
    """Den falska tolken ligger där filens innehåll hade pekat utan formatkontrollen eller med
    en för slapp, så att provet visar att filen inte kan peka tolken någon annanstans."""
    innehall = felaktigt_innehall(fall)
    skriv_versionen(sandladan.klon, innehall)
    shutil.rmtree(sandladan.tolk)
    for tolken in naiva_tolkar(sandladan.tolk, innehall):
        _skriv_tolken(tolken)

    resultat = _kor(sandladan)

    assert resultat.returncode != 0, resultat.stderr
    assert not _claude_startade(sandladan), _anropen(sandladan)
