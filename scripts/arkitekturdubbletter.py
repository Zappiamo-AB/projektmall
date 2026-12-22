"""Dubbletterna i arkitekturmåtten: block som finns i två filer, med jscpd (beslut R8).

jscpd läser de flesta språk. Avsnittet `arkitektur.dubbletter` i `config/grindar.json` säger
vilka kataloger som läses (`kataloger`), med vilka av jscpd:s format (`format`, till exempel
`python`, `go` eller `rust`), vilka filändelser som söks efter kommentarer som gömmer
dubbletter (`filandelser`) och hur jscpd startas (`jscpd`, där `{rot}` blir projektets rot).
Utan kataloger körs inte jscpd, och projektet har då ingen grind för dubbletter.

Tröskeln (antal tokens) står i baslinjen. jscpd körs utan sina gränser för stora filer, som
annars hoppar tyst över filer över 1 MB, och utan konfigfil och `.gitignore`, som annars kan
gömma dubbletter. Kommentarerna `jscpd:ignore-start` och `jscpd:ignore-end` listas, så att
grinden kan säga till om dem.
"""

# Grindarna ska gå att köra med macOS `/usr/bin/python3`, som är Python 3.9.
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import grindinstallning

STANDARD_MIN_TOKENS = 50  # jscpd:s standard
STANDARD_JSCPD = ["npx", "--prefix", "{rot}", "--no-install", "jscpd"]
JSCPD_MAX_STORLEK = "100mb"
JSCPD_MAX_RADER = "1000000"
IGNORE_KOMMENTAR = re.compile(r"jscpd:ignore-(start|end)")


@dataclass(frozen=True)
class Dubblettblock:
    """Ett block som finns i två filer, med raderna i varje fil."""

    filer: tuple[str, str]
    rader: tuple[str, str]


@dataclass(frozen=True)
class Installningen:
    """Avsnittet `arkitektur.dubbletter` i `config/grindar.json`."""

    kataloger: list[str]
    format: list[str]
    filandelser: list[str]
    jscpd: list[str]

    @classmethod
    def ur_avsnittet(cls, avsnittet: dict[str, Any]) -> Installningen:
        return cls(
            kataloger=grindinstallning.texterna(avsnittet, "kataloger", []),
            format=grindinstallning.texterna(avsnittet, "format", []),
            filandelser=grindinstallning.texterna(avsnittet, "filandelser", []),
            jscpd=grindinstallning.texterna(avsnittet, "jscpd", STANDARD_JSCPD),
        )


def min_tokens_ur_baslinjen(baslinjen: dict[str, Any]) -> int:
    """Tröskeln för jscpd ur baslinjen, eller standardvärdet när den saknas."""
    return int(baslinjen.get("dubbletter", {}).get("min_tokens", STANDARD_MIN_TOKENS))


def _jscpd_kommandot(
    rot: Path, installningen: Installningen, min_tokens: int, utkatalog: Path
) -> list[str]:
    formaten = ["--format", ",".join(installningen.format)] if installningen.format else []
    return [
        *grindinstallning.kommandot(rot, installningen.jscpd),
        "--silent",
        "--no-gitignore",
        "--absolute",
        *formaten,
        "--min-tokens",
        str(min_tokens),
        "--max-size",
        JSCPD_MAX_STORLEK,
        "--max-lines",
        JSCPD_MAX_RADER,
        "--reporters",
        "json",
        "--output",
        str(utkatalog),
        *(str(rot / katalog) for katalog in installningen.kataloger),
    ]


def _kor_jscpd(kommando: list[str], utkatalog: Path) -> dict[str, Any]:
    """Kör jscpd i den tomma utkatalogen, så att ingen konfigfil läses, och läser rapporten."""
    try:
        resultat = subprocess.run(
            kommando, cwd=utkatalog, capture_output=True, text=True, check=False
        )
    except OSError as fel:
        raise SystemExit(f"jscpd gick inte att starta ({' '.join(kommando)}): {fel}") from fel
    if resultat.returncode != 0:
        raise SystemExit(f"jscpd misslyckades:\n{resultat.stdout}{resultat.stderr}")
    rapport: dict[str, Any] = json.loads(
        (utkatalog / "jscpd-report.json").read_text(encoding="utf-8")
    )
    return rapport


def _relativ(sokvag: str, rot: Path) -> str:
    return Path(sokvag).resolve().relative_to(rot.resolve()).as_posix()


def _blocket(dubblett: dict[str, Any], rot: Path) -> Dubblettblock:
    """Ett block ur jscpd:s rapport, med filerna i bokstavsordning."""
    sidor = sorted(
        (
            _relativ(fil["name"], rot),
            f"{fil['startLoc']['line']}-{fil['endLoc']['line']}",
        )
        for fil in (dubblett["firstFile"], dubblett["secondFile"])
    )
    return Dubblettblock(
        filer=(sidor[0][0], sidor[1][0]),
        rader=(f"{sidor[0][0]}:{sidor[0][1]}", f"{sidor[1][0]}:{sidor[1][1]}"),
    )


def dubblettblocken(
    rot: Path, installningen: Installningen, min_tokens: int
) -> list[Dubblettblock]:
    """Blocken som finns i två olika filer. Dubbletter inom en fil ser CodeScene redan."""
    if not any((rot / katalog).is_dir() for katalog in installningen.kataloger):
        return []
    with tempfile.TemporaryDirectory() as namn:
        utkatalog = Path(namn)
        kommando = _jscpd_kommandot(rot, installningen, min_tokens, utkatalog)
        rapport = _kor_jscpd(kommando, utkatalog)
    blocken = [_blocket(dubblett, rot) for dubblett in rapport.get("duplicates", [])]
    return sorted(
        (block for block in blocken if block.filer[0] != block.filer[1]),
        key=lambda block: block.rader,
    )


def dubbletterna(blocken: list[Dubblettblock], min_tokens: int) -> dict[str, Any]:
    """Rapportens del om dubbletterna: tröskeln och antalet block per filpar."""
    per_par = Counter(block.filer for block in blocken)
    return {
        "min_tokens": min_tokens,
        "par": [
            {"filer": list(filer), "antal_block": antal} for filer, antal in sorted(per_par.items())
        ],
    }


def _ignore_i_filen(fil: Path, rot: Path) -> list[str]:
    rader = fil.read_text(encoding="utf-8", errors="replace").splitlines()
    return [
        f"{_relativ(str(fil), rot)}:{nummer}"
        for nummer, rad in enumerate(rader, start=1)
        if IGNORE_KOMMENTAR.search(rad)
    ]


def ignorerade_rader(rot: Path, installningen: Installningen) -> list[str]:
    """Raderna (`fil:rad`) med `jscpd:ignore-start` eller `jscpd:ignore-end`."""
    filerna = sorted(
        fil
        for katalog in installningen.kataloger
        for fil in (rot / katalog).rglob("*")
        if fil.suffix in installningen.filandelser and fil.is_file()
    )
    return [rad for fil in filerna for rad in _ignore_i_filen(fil, rot)]
