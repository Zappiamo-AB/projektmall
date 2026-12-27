"""Sessionen får inte skriva under `/opt/homebrew` (beslut R1 punkt 3, issue #12).

Den autonoma sessionen kör skydden med `/opt/homebrew/bin/python` följt av versionen i
`.python-version` och `-E -s` (beslut R1 punkt 4). `-E -s` stänger inte `.pth`-filer i tolkens
egen `site-packages`, så profilen har en egen Seatbelt-regel som nekar skrivning under
`/opt/homebrew`, oavsett nonos bas och grupperna i `agent/projekt.json`.

Proven kontrollerar profilen, nonos upplösta profil och ett riktigt skrivförsök i sandlådan.
Skrivförsöket skapar filen med `O_CREAT|O_EXCL` (`set -C` i skalet), under ett namn som inte
finns. Lyckas det, tas filen bort av provet utanför sandlådan och provet fallerar.
"""

from __future__ import annotations

import dataclasses
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import agentprofil as skript

HOMEBREW = "/opt/homebrew"
REGELN = '(deny file-write* (subpath "/opt/homebrew"))'
SKRIVANDE = ("allow", "write", "allow_file", "write_file")
NONO = shutil.which("nono")
utan_nono = pytest.mark.skipif(NONO is None, reason="nono är inte installerat")
utan_homebrew = pytest.mark.skipif(not Path(HOMEBREW).is_dir(), reason="/opt/homebrew saknas")


def _session(rot: Path) -> skript.Session:
    gitdir = f"{rot}/repo/.git"
    return skript.Session(
        worktree=f"{rot}/worktree",
        gitdir=gitdir,
        egen_gitdata=f"{gitdir}/worktrees/gren",
        gitconfig=f"{rot}/delat/gitconfig",
        klon=f"{rot}/regler",
        hem=f"{rot}/hem/session",
        claude_token="op://valv/claude/credential",
        codescene_token="",
    )


def _ror_homebrew(sokvag: str) -> bool:
    """Sant om sökvägen är `/opt/homebrew`, ligger under den eller är en katalog ovanför."""
    sokvag = sokvag.rstrip("/")
    under = f"{sokvag}/".startswith(f"{HOMEBREW}/")
    ovanfor = f"{HOMEBREW}/".startswith(f"{sokvag}/")
    return under or ovanfor


def _skrivbara_sokvagar(profil: dict[str, Any]) -> list[str]:
    filsystem = profil["filesystem"]
    return [sokvag for nyckel in SKRIVANDE for sokvag in filsystem.get(nyckel, [])]


# --- Profilen ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("bas", "grupper"), [(skript.PROJEKT.nono_bas, skript.PROJEKT.nono_grupper), ("go-dev", ())]
)
def test_profilen_nekar_skrivning_under_homebrew_oavsett_bas(
    bas: str, grupper: tuple[str, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    projektet = dataclasses.replace(skript.PROJEKT, nono_bas=bas, nono_grupper=grupper)
    monkeypatch.setattr(skript, "PROJEKT", projektet)
    regler = skript.profil(_session(Path("/Users/agare/prov")))["unsafe_macos_seatbelt_rules"]
    assert REGELN in regler


def test_ingen_seatbelt_regel_slapper_igenom_skrivning_under_homebrew() -> None:
    regler = skript.profil(_session(Path("/Users/agare/prov")))["unsafe_macos_seatbelt_rules"]
    assert [r for r in regler if r.startswith("(allow") and HOMEBREW in r] == []


def test_profilen_ger_ingen_skrivratt_under_homebrew_eller_ovanfor() -> None:
    profil = skript.profil(_session(Path("/Users/agare/prov")))
    assert [s for s in _skrivbara_sokvagar(profil) if _ror_homebrew(s)] == []


@pytest.mark.parametrize("sokvag", ["/", "/opt", "/opt/homebrew", "/opt/homebrew/lib"])
def test_kontrollen_av_skrivratt_fangar_homebrew_och_katalogerna_ovanfor(sokvag: str) -> None:
    assert _ror_homebrew(sokvag)


@pytest.mark.parametrize("sokvag", ["/opt/homebrewx", "/Users/agare", "/private/tmp"])
def test_kontrollen_av_skrivratt_slapper_andra_kataloger(sokvag: str) -> None:
    assert not _ror_homebrew(sokvag)


# --- Nonos upplösta profil -----------------------------------------------------------------


def _skriv_profilen(katalog: Path, profil: dict[str, Any]) -> Path:
    fil = katalog / "profil.json"
    fil.write_text(json.dumps(profil), encoding="utf-8")
    return fil


def _nono_visar(fil: Path, *format_: str) -> dict[str, Any]:
    assert NONO is not None
    svar = subprocess.run(
        (NONO, "profile", "show", str(fil), *format_),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert svar.returncode == 0, svar.stdout + svar.stderr
    visad: dict[str, Any] = json.loads(svar.stdout)
    return visad


@utan_nono
def test_nonos_upplosta_profil_ger_ingen_skrivratt_under_homebrew(tmp_path: Path) -> None:
    fil = _skriv_profilen(tmp_path, skript.profil(_session(tmp_path.resolve())))
    tillstand = _nono_visar(fil, "--format", "manifest")["filesystem"]["grants"]
    skrivbara = [t["path"] for t in tillstand if t["access"] in ("write", "readwrite")]
    assert [s for s in skrivbara if _ror_homebrew(s)] == []


@utan_nono
def test_nonos_upplosta_profil_har_regeln_som_nekar_homebrew(tmp_path: Path) -> None:
    fil = _skriv_profilen(tmp_path, skript.profil(_session(tmp_path.resolve())))
    assert REGELN in _nono_visar(fil, "--json")["unsafe_macos_seatbelt_rules"]


# --- Ett riktigt skrivförsök i sandlådan ---------------------------------------------------


def _provprofil(rot: Path, extra_skrivratt: list[str]) -> dict[str, Any]:
    """Profilens filsystem och skrivskydd ovanpå projektets bas, utan hemligheter och med ett
    nätverk utan värdar. `extra_skrivratt` står för en bas eller grupp som ger skrivrätt."""
    profil = skript.profil(_session(rot))
    falt = ("meta", "extends", "groups", "workdir", "unsafe_macos_seatbelt_rules")
    provet = {nyckel: profil[nyckel] for nyckel in falt}
    filsystem = dict(profil["filesystem"])
    filsystem["allow"] = [*filsystem["allow"], *extra_skrivratt]
    return {
        **provet,
        "filesystem": filsystem,
        "network": {"network_profile": None, "allow_domain": []},
    }


def _skapa_i_sandladan(profil: Path, worktree: Path, fil: str) -> subprocess.CompletedProcess[str]:
    """Skapar filen med O_CREAT|O_EXCL i sandlådan. Ingen fil skrivs över."""
    assert NONO is not None
    kommando = (NONO, "run", "-s", "--profile", str(profil), "--allow-cwd", "--")
    skalet = ("/bin/sh", "-c", 'set -C; : > "$1"', "sh", fil)
    return subprocess.run(
        (*kommando, *skalet), cwd=worktree, capture_output=True, text=True, timeout=60, check=False
    )


def _forsok(
    tmp_path: Path, extra_skrivratt: list[str], fil: str
) -> subprocess.CompletedProcess[str]:
    rot = tmp_path.resolve()
    worktree = rot / "worktree"
    worktree.mkdir(exist_ok=True)
    profil = _skriv_profilen(rot, _provprofil(rot, extra_skrivratt))
    return _skapa_i_sandladan(profil, worktree, fil)


def _ta_bort_om_skapad(fil: Path, svar: subprocess.CompletedProcess[str]) -> None:
    """Filen skapades av provet (O_EXCL) bara om kommandot lyckades."""
    if svar.returncode == 0 and fil.exists():
        fil.unlink()


@utan_nono
@utan_homebrew
def test_sandladan_kan_skriva_i_worktreen(tmp_path: Path) -> None:
    """Visar att skrivförsöket nedan nekas av skyddet och inte av ett trasigt prov."""
    fil = tmp_path.resolve() / "worktree" / "prov.txt"
    svar = _forsok(tmp_path, [], str(fil))
    assert svar.returncode == 0, svar.stdout + svar.stderr
    assert fil.exists()


@utan_nono
@utan_homebrew
@pytest.mark.parametrize(
    "extra_skrivratt", [[], [HOMEBREW]], ids=["projektets-bas", "bas-med-skrivratt-i-homebrew"]
)
def test_sandladan_nekas_att_skapa_en_fil_under_homebrew(
    extra_skrivratt: list[str], tmp_path: Path
) -> None:
    fil = Path(HOMEBREW) / f".nono-prov-{uuid.uuid4().hex}"
    svar = _forsok(tmp_path, extra_skrivratt, str(fil))
    try:
        assert svar.returncode != 0, f"{fil} gick att skapa i sandlådan"
        assert "Operation not permitted" in svar.stderr, svar.stdout + svar.stderr
    finally:
        _ta_bort_om_skapad(fil, svar)
