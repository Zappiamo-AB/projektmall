"""Det som en autonom session inte får skriva: kärnan och projektets egna tillägg.

Kärnan är skyddad i alla projekt: specarna, constitution, Spec Kits tillägg, `.claude/`,
`.github/`, `agent/`, skripten som skyddar sessionen, `Makefile` och grindarna med
baslinjerna och adaptrarna. Projektets egna skyddade filer och kataloger
står i `agent/projekt.json` (scripts/agentprojekt.py). Hooken (scripts/agentskydd.py) nekar
skrivningar i allt detta, och profilen (scripts/agentprofil.py) skrivskyddar det i sandlådan.

Går inställningen inte att läsa är `PROJEKTFEL` skälet, och hooken nekar då alla anrop.
"""

# Starten kör skripten med Homebrews Python i versionen i .python-version (beslut R1).
from __future__ import annotations

import re
from pathlib import Path

import agentprojekt
from agentprojekt import Projekt

# Adaptrarna lämnar grindarnas data, så en session som ändrar dem kan sänka ribban.
# Spec Kits tillägg har hookar som styr arbetssättet, till exempel `issuekrav`, och en session
# får inte stänga av dem (beslut R6 punkt 2). Resten av `.specify/` går att skriva, eftersom
# Spec Kit skriver `feature.json` där.
KARNANS_KATALOGER = (
    ".claude",
    ".github",
    ".specify/extensions",
    "agent",
    "scripts/adaptrar",
)
KARNANS_FILER = (
    ".mcp.json",
    ".specify/memory/constitution.md",
    # Registret över Spec Kits hookar (beslut R6 punkt 2).
    ".specify/extensions.yml",
    # Den fasta tolkens version (beslut R1 punkt 4). En session får inte byta tolk.
    ".python-version",
    "scripts/agentskydd.py",
    "scripts/agentskyddat.py",
    "scripts/agentbetrodda.py",
    "scripts/agentflaggor.py",
    "scripts/agentkedja.py",
    "scripts/agentprojekt.py",
    "scripts/agentsession.py",
    "scripts/agentstopp.py",
    "scripts/agenttoken.py",
    "scripts/agentprofil.py",
    "scripts/subagentskydd.py",
    "scripts/omradesskydd.py",
    # `make check` är projektets gemensamma gränssnitt för alla kontroller.
    "Makefile",
    # Grindarna, deras inställning och baslinjerna (beslut R8). En session får inte sänka
    # ribban, till exempel genom att lägga till en lucka i baslinjen.
    "config/grindar.json",
    "config/arkitektur-baslinje.json",
    "config/tackning-baslinje.json",
    "config/kravmatris-baslinje.json",
    "scripts/grindinstallning.py",
    "scripts/arkitekturmatt.py",
    "scripts/arkitekturhistorik.py",
    "scripts/arkitekturdubbletter.py",
    "scripts/arkitekturgrind.py",
    "scripts/tackning.py",
    "scripts/tackningsgrind.py",
    "scripts/kravmatris.py",
    "scripts/kravmatris_data.py",
    "scripts/kravmatrisgrind.py",
    "scripts/matt.py",
    "scripts/matt_insamling.py",
    "docs/matt/historik.json",
)


def skyddade_filer(projekt: Projekt) -> tuple[str, ...]:
    return (*KARNANS_FILER, *projekt.skyddade_filer)


def skyddade_kataloger(projekt: Projekt) -> tuple[str, ...]:
    return (*KARNANS_KATALOGER, *projekt.skyddade_kataloger)


def skyddade_monster(projekt: Projekt) -> tuple[re.Pattern[str], re.Pattern[str]]:
    """Mönstren för det skyddade och för katalogerna som har en skyddad fil under sig.

    Det första matchar en skyddad fil eller katalog, räknad från worktreen. Det andra matchar
    en katalog som `find -delete` inte får börja i, till exempel `config` när
    `config/regler.toml` är skyddad. Jämförs med små bokstäver, eftersom filsystemet på macOS
    inte skiljer på stora och små.
    """
    filer = skyddade_filer(projekt)
    skyddat = re.compile(
        "|".join(
            [
                r"specs/[^/]+/spec\.md",
                *(re.escape(fil.casefold()) for fil in filer),
                *(re.escape(k.casefold()) + "(/.*)?" for k in skyddade_kataloger(projekt)),
            ]
        )
    )
    foraldrar = {str(katalog).casefold() for fil in filer for katalog in Path(fil).parents}
    over = sorted(foraldrar - {"."})
    har_skyddat = re.compile("|".join([r"specs(/[^/]+)?", *map(re.escape, over)]))
    return skyddat, har_skyddat


def las_projektet() -> tuple[Projekt, str]:
    """Projektets inställning, och skälet att neka allt om den inte går att läsa."""
    try:
        return agentprojekt.las(agentprojekt.STANDARDFIL), ""
    except agentprojekt.Projektfel as fel:
        return Projekt(namn="okant", repo="okant/okant"), f"agent/projekt.json: {fel}"


PROJEKT, PROJEKTFEL = las_projektet()
