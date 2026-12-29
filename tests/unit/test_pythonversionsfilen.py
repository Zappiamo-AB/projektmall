"""Hooken och profilen tar den fasta tolkens version ur klonens `.python-version` (beslut R1
punkt 4, issue #21).

`scripts/agentskydd.py` och `scripts/agentprofil.py` körs här som i starten, från en temporär
klon med `agent/`, `scripts/` och en egen `.python-version` i roten. Proven byter versionen i
filen och visar att hookkommandona och proxyns kommando följer med, och att en saknad fil
eller ett annat format än `3.NN` och `3.NN.N` gör att inställningarna inte skrivs, att
profilen inte skapas och att hooken nekar.
"""

from __future__ import annotations

import json
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from pythonversionen import (
    FELAKTIGA,
    GILTIGA_FORMAT,
    GILTIGA_RATTELSEDELAR,
    HOMEBREWS_PYTHON,
    felaktigt_innehall,
    med_rattelse,
    nasta_version,
    skriv_versionen,
)

ROT = Path(__file__).resolve().parents[2]
NEKA = 2
PROFILENS_ARGUMENT = (
    "--worktree",
    "/Users/agare/orca/exempel/gren",
    "--gitdir",
    "/Users/agare/repon/exempel/.git",
    "--egen-gitdata",
    "/Users/agare/repon/exempel/.git/worktrees/gren",
    "--gitconfig",
    "/Users/agare/.local/state/exempel-agent/sessioner/delat/gitconfig",
    "--klon",
    "/Users/agare/.local/share/exempel-agent/regler",
    "--hem",
    "/Users/agare/.local/share/exempel-agent/hem/exempel-101500-4711",
    "--claude-token",
    "op://valv/claude/credential",
)


@dataclass(frozen=True)
class Klonen:
    """Klonen, en worktree och revisionsspåret utanför den."""

    rot: Path
    worktree: Path
    logg: Path


@pytest.fixture
def klonen(tmp_path: Path) -> Klonen:
    rot = tmp_path.resolve() / "regler"
    shutil.copytree(ROT / "agent", rot / "agent")
    shutil.copytree(ROT / "scripts", rot / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
    worktree = tmp_path.resolve() / "worktree"
    worktree.mkdir()
    return Klonen(rot=rot, worktree=worktree, logg=tmp_path.resolve() / "revisionsspar.jsonl")


def _kor(
    klonen: Klonen, skriptet: str, *argument: str, indata: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-E", "-s", str(klonen.rot / "scripts" / skriptet), *argument],
        input=indata,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _installningar(klonen: Klonen) -> subprocess.CompletedProcess[str]:
    return _kor(klonen, "agentskydd.py", "installningar", str(klonen.worktree), str(klonen.logg))


def _hookarnas_tolkar(installningar: dict[str, Any]) -> set[str]:
    kommandon = [
        hook["command"]
        for grupper in installningar["hooks"].values()
        for grupp in grupper
        for hook in grupp["hooks"]
    ]
    return {shlex.split(kommando)[0] for kommando in kommandon}


def _hooken(klonen: Klonen, kommando: str) -> subprocess.CompletedProcess[str]:
    anrop = json.dumps({"tool_name": "Bash", "tool_input": {"command": kommando}, "cwd": ""})
    plats = (str(klonen.worktree), str(int(time.time())), str(klonen.logg))
    return _kor(klonen, "agentskydd.py", "hook", *plats, indata=anrop)


def _profilen(klonen: Klonen) -> subprocess.CompletedProcess[str]:
    return _kor(klonen, "agentprofil.py", *PROFILENS_ARGUMENT)


def _proxyns_tolkar(profil: dict[str, Any]) -> set[tuple[str, ...]]:
    hamtning = profil["credential_capture"]
    return {tuple(hamtning[namn]["command"][:3]) for namn in ("github", "github_git")}


# --- Versionen byts i filen --------------------------------------------------------------------


@pytest.mark.parametrize("rattelse", GILTIGA_RATTELSEDELAR, ids=GILTIGA_FORMAT)
def test_hookarna_kors_med_tolken_for_versionen_i_klonens_fil(
    rattelse: str, klonen: Klonen
) -> None:
    """Ett byte till en nyare Python är att ändra filen, och med en rättelsedel används bara
    `3.NN` (beslut R1 punkt 4)."""
    nasta = nasta_version()
    skriv_versionen(klonen.rot, med_rattelse(nasta, rattelse))

    resultat = _installningar(klonen)

    assert resultat.returncode == 0, resultat.stderr
    assert _hookarnas_tolkar(json.loads(resultat.stdout)) == {f"{HOMEBREWS_PYTHON}{nasta}"}


@pytest.mark.parametrize("rattelse", GILTIGA_RATTELSEDELAR, ids=GILTIGA_FORMAT)
def test_proxyn_kor_token_skriptet_med_tolken_for_versionen_i_klonens_fil(
    rattelse: str, klonen: Klonen
) -> None:
    nasta = nasta_version()
    skriv_versionen(klonen.rot, med_rattelse(nasta, rattelse))

    resultat = _profilen(klonen)

    assert resultat.returncode == 0, resultat.stderr
    assert _proxyns_tolkar(json.loads(resultat.stdout)) == {
        (f"{HOMEBREWS_PYTHON}{nasta}", "-E", "-s")
    }


@pytest.mark.parametrize("rattelse", GILTIGA_RATTELSEDELAR, ids=GILTIGA_FORMAT)
def test_hooken_slapper_igenom_git_status_med_en_giltig_fil(rattelse: str, klonen: Klonen) -> None:
    """Kontrollen till provet nedan: samma anrop i samma klon släpps igenom."""
    nasta = nasta_version()
    skriv_versionen(klonen.rot, med_rattelse(nasta, rattelse))

    resultat = _hooken(klonen, "git status")

    assert resultat.returncode == 0, resultat.stderr


# --- En saknad fil eller ett annat format ------------------------------------------------------


@pytest.mark.parametrize("fall", FELAKTIGA)
def test_med_en_felaktig_fil_skrivs_inga_installningar(fall: str, klonen: Klonen) -> None:
    """Utan inställningarna startar ingen session (`agent/i_sandladan.sh`)."""
    skriv_versionen(klonen.rot, felaktigt_innehall(fall))

    resultat = _installningar(klonen)

    assert resultat.returncode != 0, resultat.stdout
    assert resultat.stdout == ""


@pytest.mark.parametrize("fall", FELAKTIGA)
def test_med_en_felaktig_fil_nekar_hooken(fall: str, klonen: Klonen) -> None:
    skriv_versionen(klonen.rot, felaktigt_innehall(fall))

    resultat = _hooken(klonen, "git status")

    assert resultat.returncode == NEKA, resultat.stderr


@pytest.mark.parametrize("fall", FELAKTIGA)
def test_med_en_felaktig_fil_skapas_ingen_profil(fall: str, klonen: Klonen) -> None:
    """Filen kan inte peka proxyns tolk någon annanstans."""
    skriv_versionen(klonen.rot, felaktigt_innehall(fall))

    resultat = _profilen(klonen)

    assert resultat.returncode != 0, resultat.stdout
    assert resultat.stdout == ""
