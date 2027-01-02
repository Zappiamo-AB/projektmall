"""Måtten i arbetsflödena: kommentaren på PR:en och historiken efter merge (beslut R8).

Projektets kontroller räknar måtten med PR:ens kod, men utan skrivrätt. Kommentaren skrivs i
ett eget jobb som bara läser artefakten och kör `scripts/matt.py` från `main`, så att ingen kod
från PR:en körs med rätten att skriva på PR:er (beslut R7 punkt 5).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROT = Path(__file__).resolve().parents[2]


def _arbetsflodet(namn: str) -> dict[str, Any]:
    flodet: dict[str, Any] = yaml.safe_load((ROT / ".github/workflows" / namn).read_text("utf-8"))
    return flodet


def _texten(jobbet: dict[str, Any]) -> str:
    return "\n".join(str(steg.get("run", "")) for steg in jobbet["steps"])


def test_projektets_kontroller_sparar_matten_utan_skrivratt() -> None:
    jobbet = _arbetsflodet("ci.yml")["jobs"]["projekt"]
    # actions: read för att läsa tidigare körningar och hämta deras mått (beslut R8 punkt 8).
    assert jobbet["permissions"] == {"contents": "read", "actions": "read"}
    assert "scripts/matt_insamling.py" in _texten(jobbet)
    uppladdningar = [s for s in jobbet["steps"] if "upload-artifact" in str(s.get("uses"))]
    assert uppladdningar and uppladdningar[0]["with"]["name"] == "matt"


def test_kommentaren_skrivs_med_skripten_fran_main() -> None:
    jobbet = _arbetsflodet("ci.yml")["jobs"]["matt"]
    assert jobbet["permissions"] == {"contents": "read", "pull-requests": "write"}
    utcheckningar = [s for s in jobbet["steps"] if "actions/checkout" in str(s.get("uses"))]
    assert utcheckningar[0]["with"]["ref"] == "${{ github.event.pull_request.base.sha }}"
    assert "make" not in _texten(jobbet).split()
    assert "scripts/matt.py kommentar" in _texten(jobbet)


def test_kommentaren_skrivs_inte_fran_en_fork() -> None:
    villkoret = _arbetsflodet("ci.yml")["jobs"]["matt"]["if"]
    assert "github.event.pull_request.head.repo.full_name == github.repository" in villkoret


def test_bocka_av_sparar_matten_i_historiken() -> None:
    jobbet = _arbetsflodet("bocka-av.yml")["jobs"]["bocka-av"]
    assert jobbet["permissions"]["actions"] == "read"
    texten = _texten(jobbet)
    assert "--name matt" in texten
    assert "scripts/matt.py historik" in texten
    assert "chore(tasks): bocka av uppgifterna och spara måtten" in texten


def test_matten_sparas_bara_nar_insamlingen_lyckades() -> None:
    texten = _texten(_arbetsflodet("ci.yml")["jobs"]["projekt"])
    assert "scripts/matt_insamling.py > matt.tmp" in texten
    assert "mv matt.tmp matt.json" in texten


def test_ett_trasigt_matt_stoppar_inte_avbockningen() -> None:
    texten = _texten(_arbetsflodet("bocka-av.yml")["jobs"]["bocka-av"])
    assert '|| echo "::warning::Måtten från #$PR gick inte att läsa' in texten
