"""Det som en autonom session inte får skriva: kärnan och projektets egna tillägg.

Kärnan är skyddad i alla projekt: specarna, constitution, Spec Kits tillägg, `.claude/`,
`.github/`, `agent/`, skripten som skyddar sessionen, skripten för betrodd text med listan
över avsändare, skripten som CI kör, `Makefile` och grindarna med baslinjerna och adaptrarna.
Projektets egna skyddade filer och kataloger står i `agent/projekt.json`
(scripts/agentprojekt.py), också skripten som bara projektets egna arbetsflöden kör. Hooken
(scripts/agentskydd.py) nekar skrivningar i allt detta, och profilen (scripts/agentprofil.py)
skrivskyddar det i sandlådan. En session får läsa och köra skripten.

Katalogerna ovanför det skyddade (`overkataloger`) ska stå kvar där de är. Det oskyddade i dem
går att skriva. Hooken och profilen använder samma lista.

En sökväg med jokertecken prövas mot allt som den kan träffa (`kan_traffa`), utan att läsa
disken. Den jämförs med `skyddade_poster` och `overkatalogernas_poster`.

Går inställningen inte att läsa är `PROJEKTFEL` skälet, och hooken nekar då alla anrop.
"""

# Starten kör skripten med Homebrews Python i versionen i .python-version (beslut R1).
from __future__ import annotations

import re
from collections.abc import Iterable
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
    "scripts/kommandotolk.py",
    # Listan över betrodda avsändare, skriptet som läser deras text och hooken (beslut R9). En
    # session får inte lägga till en avsändare eller öppna en annan väg till texten.
    "config/betrodda.toml",
    "scripts/betrodd_boarden.py",
    "scripts/betrodd_hamtning.py",
    "scripts/betrodd_hook.py",
    "scripts/betrodd_kommando.py",
    "scripts/betrodd_text.py",
    "scripts/betrodda_avsandare.py",
    # Skripten som CI kör från `main`, med rättigheter eller hemligheter som en session inte har
    # (beslut R6 punkt 2). De avgör om appens PR kräver ägarens godkännande, maskerar nycklar i
    # agentgranskningens logg, publicerar agentgranskningen, skriver i issues och PR:er, bockar av
    # uppgifter på `main` och kontrollerar commitarna där.
    # Övriga skript som CI kör står bland skripten för betrodd text och grindarna.
    "scripts/agarens_godkannande.py",
    "scripts/granskarens_kommandon.py",
    "scripts/konflikter.py",
    "scripts/kontrollera_main.py",
    "scripts/publicera_granskning.py",
    "scripts/uppgifter.py",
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
    # Beslutet att hoppa över `make check` för en dokumentändring, och testkommandonas tidsgräns
    # (beslut R8 punkt 8 och 10).
    "scripts/dokumentandring.py",
    "scripts/tidsgrans.py",
)


def skyddade_filer(projekt: Projekt) -> tuple[str, ...]:
    return (*KARNANS_FILER, *projekt.skyddade_filer)


def skyddade_kataloger(projekt: Projekt) -> tuple[str, ...]:
    return (*KARNANS_KATALOGER, *projekt.skyddade_kataloger)


def overkataloger(projekt: Projekt) -> tuple[str, ...]:
    """Katalogerna ovanför varje skyddad fil och katalog, räknade från worktreen.

    Till exempel `config` när `config/regler.toml` är skyddad. Skiftläget är som i listorna.
    Worktreens rot är inte med. `specs` är med bara när projektet skyddar något där. Hooken har
    alltid `specs` och specarnas kataloger i sitt mönster (`skyddade_monster`).
    """
    poster = (*skyddade_filer(projekt), *skyddade_kataloger(projekt))
    over = {str(katalog) for post in poster for katalog in Path(post).parents}
    return tuple(sorted(over - {"."}))


def skyddade_monster(projekt: Projekt) -> tuple[re.Pattern[str], re.Pattern[str]]:
    """Mönstren för det skyddade och för katalogerna som har något skyddat under sig.

    Det första matchar en skyddad fil eller katalog, räknad från worktreen. Det andra matchar
    en överkatalog (`overkataloger`), `specs` eller en specs katalog. En sådan får inte flyttas
    eller tas bort, och `find -delete` får inte börja i den. Jämförs med små bokstäver,
    eftersom filsystemet på macOS inte skiljer på stora och små.

    Gruppen `spec` i det andra mönstret är ett namn direkt i `specs/` som inte står i listan. Det
    är en överkatalog bara om det inte är en vanlig fil, till exempel `specs/README.md`.
    För `ln` räknas det alltid som en överkatalog.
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
    over = [re.escape(katalog.casefold()) for katalog in overkataloger(projekt)]
    har_skyddat = re.compile("|".join(["specs", *over, r"(?P<spec>specs/[^/]+)"]))
    return skyddat, har_skyddat


def skyddade_poster(projekt: Projekt) -> tuple[str, ...]:
    """Det skyddade, med samma innehåll som i `skyddade_monster` men skrivet med jokertecken.
    `**` går över `/`."""
    kataloger = skyddade_kataloger(projekt)
    under = (f"{katalog}/**" for katalog in kataloger)
    return ("specs/*/spec.md", *skyddade_filer(projekt), *kataloger, *under)


def overkatalogernas_poster(projekt: Projekt) -> tuple[str, ...]:
    """Katalogerna som har något skyddat under sig, skrivna som `skyddade_poster`. Den tomma
    texten är worktreens rot."""
    return ("", "specs", "specs/*", *overkataloger(projekt))


def las_projektet() -> tuple[Projekt, str]:
    """Projektets inställning, och skälet att neka allt om den inte går att läsa."""
    try:
        return agentprojekt.las(agentprojekt.STANDARDFIL), ""
    except agentprojekt.Projektfel as fel:
        return Projekt(namn="okant", repo="okant/okant"), f"agent/projekt.json: {fel}"


PROJEKT, PROJEKTFEL = las_projektet()


# --- Jokertecken ----------------------------------------------------------------------------

# Ett mönster delas i tecken. Ett vanligt tecken står för sig självt, och de här för flera:
ETT = "ett"  # ett tecken, men inte `/`
ETT_ELLER_SNEDSTRECK = "ett eller /"
FLERA = "flera"  # inget, ett eller flera tecken, men inte `/`
ALLA = "alla"  # inget, ett eller flera tecken, också `/`
SLUT = ""  # efter det sista tecknet
UPPREPAS = frozenset({FLERA, ALLA})
INTE_SNEDSTRECK = frozenset({ETT, FLERA})

JOKERTECKEN = frozenset("*?[")
# `**/`, `*`, `?`, `[...]` (också med `[:lower:]` i) eller ett vanligt tecken. En `[` som inte
# stängs före nästa `/` är ett vanligt tecken, som i skalet. I git får `/` stå i `[...]`.
MONSTRETS_DELAR = (
    r"(?P<alla>\*\*+/?)|(?P<flera>\*)"
    r"|(?P<ett>\?|\[[!^]?\]?(?:\[[:=.][^\]/]*[:=.]\]|[^\]/])*\])|."
)
DELAR = re.compile(MONSTRETS_DELAR, re.DOTALL)
DELAR_I_GIT = re.compile(MONSTRETS_DELAR.replace(r"\]/]", r"\]]"), re.DOTALL)
I_SKALET = {"alla": ALLA, "flera": FLERA, "ett": ETT}
I_GIT = {"alla": ALLA, "flera": ALLA, "ett": ETT_ELLER_SNEDSTRECK}


def tecknen(monster: str, i_git: bool = False) -> tuple[str, ...]:
    """Mönstret delat i tecken, med små bokstäver. I git går jokertecknen också över `/`."""
    betyder, monstrets_delar = (I_GIT, DELAR_I_GIT) if i_git else (I_SKALET, DELAR)
    delar = monstrets_delar.finditer(monster.casefold())
    return tuple(betyder.get(str(del_.lastgroup), del_.group()) for del_ in delar)


def _tacker(ena: str, andra: str) -> bool:
    """Sant om jokertecknet `ena` kan stå för det som `andra` är."""
    return len(ena) > 1 and not (ena in INTE_SNEDSTRECK and andra == "/")


def _kan_vara_samma_tecken(ena: str, andra: str) -> bool:
    return ena == andra or _tacker(ena, andra) or _tacker(andra, ena)


def _nasta(ena: str, andra: str) -> list[tuple[int, int]]:
    """Hur långt vi kan gå i vart och ett av mönstren från de här tecknen. Tom text betyder att
    mönstret är slut.

    Ett tecken som upprepas kan ta slut här. Kan båda mönstren stå för samma tecken går vi
    förbi det i båda, men ett som upprepas står kvar.
    """
    steg = [(1, 0)] if ena in UPPREPAS else []
    steg += [(0, 1)] if andra in UPPREPAS else []
    if all((ena, andra)) and _kan_vara_samma_tecken(ena, andra):
        steg.append((int(ena not in UPPREPAS), int(andra not in UPPREPAS)))
    return steg


def kan_vara_samma(ena: tuple[str, ...], andra: tuple[str, ...]) -> bool:
    """Sant om det finns en sökväg som båda mönstren träffar.

    Varje par av platser i mönstren prövas högst en gång, så tiden växer inte mer än längden
    på det ena gånger längden på det andra.
    """
    ena, andra = (*ena, SLUT), (*andra, SLUT)
    provade = set()
    kvar = [(0, 0)]
    while kvar:
        plats = kvar.pop()
        har, dar = plats
        if ena[har] == andra[dar] == SLUT:
            return True
        if plats in provade:
            continue
        provade.add(plats)
        kvar.extend((har + a, dar + b) for a, b in _nasta(ena[har], andra[dar]))
    return False


def har_jokertecken(text: str) -> bool:
    return bool(JOKERTECKEN & set(text))


def gar_uppat_efter_jokertecken(sokvag: str) -> bool:
    """Sant om `..` står efter ett led med jokertecken. Då beror katalogen på vad jokertecknet
    träffar, så sökvägen går inte att räkna ut."""
    fore, uppat, _ = f"{sokvag}/".rpartition("/../")
    return bool(uppat) and har_jokertecken(fore)


def kan_traffa(monster: str, poster: Iterable[str], rot: str = "", i_git: bool = False) -> bool:
    """Sant om en sökväg med jokertecken kan träffa någon av posterna. Utan jokertecken är
    svaret nej, för då prövas sökvägen som den är (`skyddade_monster`).

    Är mönstret en hel sökväg är `rot` worktreen, annars räknas båda från worktreen.
    """
    if not har_jokertecken(monster):
        return False
    monstret = tecknen(monster, i_git)
    roten = tuple(rot.casefold())
    med_rot = (roten + (("/",) if rot and post else ()) + tecknen(post) for post in poster)
    return any(kan_vara_samma(monstret, posten) for posten in med_rot)
