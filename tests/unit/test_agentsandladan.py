"""Det första kommandot i sandlådan, `agent/i_sandladan.sh`, och den fasta tolken (beslut R1).

Skriptet anropar `scripts/agentskydd.py` med `/opt/homebrew/bin/python3.12 -E -s`. Den tolken
finns inte i CI, så proven kör en kopia av skriptet i en temporär klon, där sökvägen är bytt
mot en falsk tolk som skriver sina argument i en logg och kör provets egen Python. En falsk
`claude` först i PATH skriver sina argument i samma logg.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

ROT = Path(__file__).resolve().parents[2]
SKRIPTET = ROT / "agent" / "i_sandladan.sh"
FASTA_TOLKEN = "/opt/homebrew/bin/python3.12"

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


def _byt_tolken(klon: Path, tolk: Path) -> None:
    """Klonens `agent/i_sandladan.sh` med tolken i `tolk` i stället för den fasta sökvägen."""
    texten = SKRIPTET.read_text(encoding="utf-8").replace(FASTA_TOLKEN, str(tolk))
    (klon / "agent" / "i_sandladan.sh").write_text(texten, encoding="utf-8")


@pytest.fixture
def sandladan(tmp_path: Path) -> Sandladan:
    rot = tmp_path.resolve()
    klon = rot / "regler"
    _skapa_klonen(klon)
    tolk = rot / "tolk" / "python3.12"
    _skriv_programmet(tolk, FALSK_TOLK.format(python=sys.executable))
    _byt_tolken(klon, tolk)
    bin_ = rot / "bin"
    _skriv_programmet(bin_ / "claude", FALSK_CLAUDE)
    return Sandladan(
        klon=klon,
        worktree=_skapa_worktreen(rot),
        session=rot / "hem" / "session",
        bin=bin_,
        logg=rot / "anrop.log",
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


def test_utan_den_fasta_tolken_startar_inte_claude(sandladan: Sandladan, tmp_path: Path) -> None:
    _byt_tolken(sandladan.klon, tmp_path / "saknas" / "python3.12")

    resultat = _kor(sandladan)

    assert resultat.returncode != 0, resultat.stderr
    assert not _claude_startade(sandladan), _anropen(sandladan)
