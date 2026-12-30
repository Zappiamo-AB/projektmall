"""Policyn för en autonom agentsession: en `PreToolUse`-hook (beslut R6).

Claude Code skickar varje verktygsanrop som JSON på standard in. Skriptet svarar 0 för att
tillåta och 2 för att neka, med skälet på standard fel, så att agenten får ett tydligt besked.
Reglerna:

- **Förstörande kommandon** nekas: `git reset --hard`, `git clean`, `git push --force` och
  `--delete`, `git branch -D`, `git stash`, `rm -rf` utanför worktreen, `gh pr merge`, `gh api` mot
  rulesets, hemligheter och merge, samt `orca`, `op`, `aws`, `cdk deploy`, `claude` och `nono`.
  `uv add` och `npm install <paket>` nekas, eftersom ett nytt beroende är ägarens beslut.
  Av `gh` tillåts bara `gh api`, eftersom de färdiga kommandona använder GraphQL, som är stängt.
- **Skyddade filer** får inte skrivas: kärnan (specarna, constitution, Spec Kits tillägg,
  `.github/`, `.claude/`, `agent/`, skydden själva, skripten för betrodd text och `Makefile`)
  och projektets skyddade filer och kataloger i `agent/projekt.json`
  (`scripts/agentskyddat.py`). Beskedet är att stanna och fråga ägaren.
  En **överkatalog** har något skyddat under sig, till exempel `config/`, `specs/<spec>/` och
  worktreens rot. Den får inte flyttas eller tas bort med `mv`, `rm`, `git mv` och `git rm`, och
  `mv`, `cp`, `ln`, `install` och `git mv` får inte lägga något med dess namn på dess plats.
  En överkatalog som finns får vara målet, och det oskyddade i den går att skriva. Innehållet i en
  katalog (`cp -r src/.`) får inte kopieras till en överkatalog. Med en flagga som gör målet till
  källans nya namn, till exempel `mv -T` och `ln -sfn`, får målet inte vara en överkatalog, och är
  målet en länk prövas länkens egen plats. `git checkout`, `git restore` och `git reset` får inte
  hämta en överkatalog från en annan version än HEAD. `git rm` får inte läsa sökvägarna ur en fil.
  Går inställningen inte att läsa nekas alla anrop. En relativ sökväg prövas från varje katalog som
  kommandot kan stå i efter `cd` och `git -C`. `find` med `-delete` eller `-exec` får bara
  börja där inget skyddat finns, och kommandot efter `-exec` prövas som ett eget kommando.
  **Jokertecken** (`*`, `?`, `[...]`) prövas mot allt som de kan träffa, utan att läsa disken, och
  klamrar (`{a,b}`) ersätts som i skalet först. Fler alternativ än `FLEST_ALTERNATIV` nekas, och
  ett anrop som tar längre tid att pröva än `PROVNING_TIDSGRANS`.
- **MCP**: bara CodeScenes granskningsverktyg.
- **Andras text** på GitHub läses bara med `scripts/betrodd_text.py` (beslut R9). Ett anrop som
  de andra reglerna tillåter prövas också av `scripts/betrodd_hook.py`, som ligger bredvid det
  här skriptet i klonen, så att en gren inte kan ändra prövningen. Saknas den eller kraschar den
  nekas anropet.
- **Efter 30 minuter** tillåts bara det som lämnar över: `git add`, `git commit`, `git push`,
  `git status`, `gh api` och kommandot `fraga`.

**Frågan till ägaren**: agenten kör `python3 scripts/agentskydd.py fraga '<frågan>'`.
Kommandot visar bara frågan. Det är hooken, som ser anropet, som skriver frågan i
revisionsspåret. Kopian av skriptet i worktreen behöver alltså inte veta var loggen ligger.

**Revisionsspåret** (`scripts/agentsession.py`): varje beslut blir en rad i en loggfil utanför
worktreen. Går raden inte att skriva nekas anropet.

Hooken läser bara anropet. Ett skript som agenten skriver själv syns inte här. Därför är
hooken ett skyddsräcke, och sandlådan och GitHub är gränserna. Skyddet nekar när det inte kan
avgöra: ett anrop eller ett kommando som inte går att tolka, eller en starttid som saknas.

Starten (`agent/i_sandladan.sh`) kopplar in hooken från klonen av `main`, tillsammans med
Stop-hooken `scripts/agentstopp.py`, med
`claude --setting-sources project --settings "$(agentskydd.py installningar <worktree> <logg>)"`.
Skriptet körs alltså aldrig från worktreen, och sessionens egna användarinställningar läses
inte. Det använder bara standardbiblioteket och körs med Homebrews Python i versionen i
`.python-version` (beslut R1).

Starten skriver också sessionens `.claude.json` med `agentskydd.py betrodda <worktree>`
(`scripts/agentbetrodda.py`).
"""

# Hookarna kör skriptet med Homebrews Python i versionen i .python-version (beslut R1).
from __future__ import annotations

import dataclasses
import itertools
import json
import os
import re
import shlex
import sys
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

import agentprojekt
import betrodd_hook
from agentbetrodda import skriver_betrodda
from agentflaggor import (
    GIT_REGLER,
    KOPIERAR,
    byter_malet,
    flytten,
    fran_en_annan_version,
    git_argument,
    har_sokvagar_i_en_fil,
    korta_flaggor,
    malkataloger,
    skal_for_beroenden,
    skal_for_gh,
    skapar_kataloger,
    utan_flaggor,
)
from agentkedja import (
    ALLA_SOKVAGAR,
    SKAL,
    SKALETS_ORD,
    Kedjan,
    Session,
    dela,
    efter_kommandot,
    egna_platser,
    expanderade,
    har_gits_skrivning,
    hela_sokvagar,
    i_katalogen,
    i_projektet,
    med_platserna,
    monstret_kan_traffa,
    omdirigeringar,
    ord_i,
    program,
    relativt_projektet,
    som_i_skalet,
    texter_till_skal,
    tolkningar_av_exec,
    utan_omdirigeringar,
    utan_variabler,
)
from agentsession import (
    GRANS_MINUTER,
    NEKA,
    OLASLIG_SESSION,
    Plats,
    TogForLangTid,
    las_anrop,
    rad,
    skriv_rad,
    starttid,
    tidsgrans,
)
from agentskyddat import (
    PROJEKT,
    PROJEKTFEL,
    gar_uppat_efter_jokertecken,
    har_jokertecken,
    overkatalogernas_poster,
    skyddade_monster,
    skyddade_poster,
)

# Den fasta tolken för versionen i klonens `.python-version` (beslut R1 punkt 4). Sökvägen är
# hel, så att PATH inte kan byta tolk. Saknas filen eller har den ett annat format är
# `TOLKFEL` skälet, och hooken nekar då alla anrop.
FASTA_TOLKEN, TOLKFEL = agentprojekt.las_fasta_tolken()
# `-E` och `-s` gör att python inte läser `PYTHONPATH` och liknande ur miljön. Katalogen som
# skriptet ligger i (klonens `scripts/`) är kvar i sökvägen, så att modulerna hittar varandra.
PYTHONFLAGGOR = ("-E", "-s")
STOPPSKRIPT = "agentstopp.py"
# Stop-hooken avbryter själv `make check` när tiden är slut. Claude Codes egen gräns för
# hooken ligger en minut efter, så att det är skriptet som svarar.
STOPP_TIDSGRANS = GRANS_MINUTER * 60 + 60
# Kommandot `fraga` känns bara igen i den form som dokumentationen anger: `python3` eller den
# fasta tolken, utan flaggor och utan variabler framför, och worktreens egen kopia av skriptet,
# som är skrivskyddad i sandlådan. Annars kunde ett eget skript med samma namn köras efter
# 30 minuter.
SKRIPT_I_WORKTREEN = "scripts/agentskydd.py"
PYTHON = frozenset({"python3", FASTA_TOLKEN} - {""})
# Samma lista som `CS_ENABLED_TOOLS` i `scripts/agentprofil.py`. Ett test håller dem lika.
CODESCENE_VERKTYG = (
    "code_health_review",
    "code_health_score",
    "pre_commit_code_health_safeguard",
    "analyze_change_set",
    "explain_code_health",
)
LASVERKTYG = frozenset({"Read", "Grep", "Glob"})
SOKVAGSFALT = ("file_path", "notebook_path")

# Det skyddade: kärnan och projektets egna filer och kataloger (scripts/agentskyddat.py).
SKYDDAT, HAR_SKYDDAT = skyddade_monster(PROJEKT)
# Samma innehåll för sökvägar med jokertecken.
SKYDDADE_POSTER = skyddade_poster(PROJEKT)
OVERKATALOGERNAS_POSTER = overkatalogernas_poster(PROJEKT)

# Ord som står framför ett annat program utan att ändra vad det gör.
KOR_ETT_ANNAT_PROGRAM = frozenset(
    {"env", "sudo", "command", "exec", "builtin", "nohup", "time", "timeout", "nice", "xargs"}
    | {"npx", "uv", "uvx"}
)
FORLED = KOR_ETT_ANNAT_PROGRAM | SKALETS_ORD
PA_PLATS = re.compile(r"--in-place.*|-\w*i\S*")

GIT_SKRIVER_FILER = frozenset({"checkout", "restore", "apply", "rm", "mv"})
GIT_LAMNAR_OVER = frozenset({"add", "commit", "push", "status"})
CDK_UTAN_AWS = frozenset({"synth", "synthesize", "ls", "list", "doctor"})
UTANFOR_SESSIONEN = frozenset({"orca", "op", "aws", "claude", "nono"})
SKRIVER_FILER = frozenset({"touch", "truncate", "chmod", "tee"})
SKRIVER_PA_PLATS = frozenset({"sed", "perl"})
BYTER_KATALOG = frozenset({"cd", "pushd"})
# Varje `cd` kan fördubbla antalet kataloger som kommandot kan stå i. Fler än så här nekas.
FLEST_KATALOGER = 16
FIND_KOR = frozenset({"-exec", "-ok"})
FIND_KOR_I_FILENS_KATALOG = frozenset({"-execdir", "-okdir"})
FIND_SKRIVER = frozenset({"-delete"}) | FIND_KOR | FIND_KOR_I_FILENS_KATALOG
FIND_SKRIVER_FIL = frozenset({"-fprint", "-fprint0", "-fprintf", "-fls"})
FIND_ORD = FIND_SKRIVER | FIND_SKRIVER_FIL

FRAGA_AGAREN = "är skyddad i en autonom session. Stanna och fråga ägaren"
HAR_SKYDDAT_UNDER_SIG = (
    "är en katalog med skyddade filer under sig. Ta enskilda filer i stället, eller stanna och "
    "fråga ägaren"
)
FRAN_EN_ANNAN_VERSION = (
    "är en katalog med skyddade filer under sig och får inte hämtas från en annan version än "
    "HEAD. Skriv sökvägar från indexet efter `--`, ta enskilda filer i stället, eller stanna och "
    "fråga ägaren"
)
TIDEN_AR_SLUT = (
    "Tiden är slut (30 minuter). Lämna över: git add, git commit, git push origin HEAD "
    "och öppna ett utkast till PR med gh api (docs/autonomt.md)"
)
OTOLKBART = "kommandot går inte att tolka. Skriv det enklare, ett kommando i taget"
DELAT_FIND = (
    "ett find-uttryck står utan find och går inte att pröva. Skriv find med ett enda -exec, "
    "sist i kommandot"
)
KLAMRARNA = (
    "klamrarna eller parenteserna i kommandot går inte att pröva. Skriv sökvägarna var för sig, "
    "eller stanna och fråga ägaren"
)
GITS_SKRIVNING = (
    "är skriven på gits eget sätt, med `:` först eller bakstreck, och går inte att pröva. Skriv "
    "sökvägen som den är, eller stanna och fråga ägaren"
)
SOKVAGAR_I_EN_FIL = (
    "git rm med sökvägarna i en fil går inte att pröva. Skriv sökvägarna i kommandot, eller "
    "stanna och fråga ägaren"
)
UPPAT_EFTER_JOKERTECKEN = (
    "har `..` efter ett jokertecken och går inte att pröva. Skriv sökvägen utan `..`, eller "
    "stanna och fråga ägaren"
)
TOG_FOR_LANG_TID = "kommandot tar för lång tid att pröva. Dela upp det i flera anrop"
# Claude Code avbryter hooken efter `HOOK_TIDSGRANS` sekunder. Prövningen slutar före det, så
# att det är hooken som svarar.
HOOK_TIDSGRANS = 10
PROVNING_TIDSGRANS = 5
OSKRIVBAR_LOGG = "revisionsspåret går inte att skriva"
EFTER_FRAGAN = (
    "Frågan står i revisionsspåret när sessionen är autonom. Pusha det som är gjort, öppna "
    "ett utkast till PR med frågan överst och avsluta med frågan som ditt sista svar, så att "
    "ägaren ser den."
)


Regel = Callable[[list[str], Session], "str | None"]
ProvarFil = Callable[[Path], bool]


def forsta_skalet(skal: Iterable[str | None]) -> str | None:
    """Det första skälet att neka, eller None om inget finns."""
    return next((ett for ett in skal if ett is not None), None)


# --- Sökvägar -------------------------------------------------------------------------------


def ar_skyddad(sokvag: str, session: Session) -> bool:
    relativa = [ett for ett in i_projektet(sokvag, session) if ett is not None]
    if any(SKYDDAT.fullmatch(relativ) for relativ in relativa):
        return True
    return monstret_kan_traffa(sokvag, session, SKYDDADE_POSTER)


def stannar_i_projektet(sokvag: str, session: Session) -> bool:
    """Sant om sökvägen ligger under worktreen. Worktreen själv och variabler räknas inte."""
    return "$" not in sokvag and all(i_projektet(sokvag, session))


def har_skyddat_under_sig(hel: Path, projekt: Path, ar_fil: ProvarFil) -> bool:
    """Worktreens rot har alltid det. En vanlig fil direkt i `specs/` har det inte."""
    relativ = relativt_projektet(hel, projekt)
    traff = HAR_SKYDDAT.fullmatch(relativ) if relativ else None
    if traff is None:
        return relativ == ""
    return not (traff["spec"] and ar_fil(hel))


def ar_overkatalog(sokvag: str, session: Session, ar_fil: ProvarFil = Path.is_file) -> bool:
    """Sant om katalogen har något skyddat under sig. En sökväg som saknas på disk räknas som
    en katalog, och en länk som det den pekar på."""
    hela = hela_sokvagar(sokvag, session)
    if any(har_skyddat_under_sig(hel, session.projekt, ar_fil) for hel in hela):
        return True
    return monstret_kan_traffa(sokvag, session, OVERKATALOGERNAS_POSTER)


def utan_skyddat(sokvag: str, session: Session) -> bool:
    """Sant om katalogen ligger i worktreen och varken är skyddad eller har något skyddat
    under sig."""
    if not stannar_i_projektet(sokvag, session) or ar_skyddad(sokvag, session):
        return False
    return not ar_overkatalog(sokvag, session)


def skal_for_skyddade(sokvagar: Iterable[str], session: Session) -> str | None:
    """Skälet att neka om någon av sökvägarna är en skyddad fil."""
    skyddade = [sokvag for sokvag in sokvagar if ar_skyddad(sokvag, session)]
    if ALLA_SOKVAGAR in skyddade:
        return KLAMRARNA
    if not skyddade:
        return None
    gar_uppat = gar_uppat_efter_jokertecken(skyddade[0])
    return f"{skyddade[0]} {UPPAT_EFTER_JOKERTECKEN if gar_uppat else FRAGA_AGAREN}"


def skal_for_hela(
    sokvagar: list[str], session: Session, ar_fil: ProvarFil = Path.is_file
) -> str | None:
    """Skälet att neka ett kommando som flyttar, tar bort eller lägger något på sökvägarna.
    Då räknas överkatalogerna också, eftersom hela katalogen följer med."""
    over = [sokvag for sokvag in sokvagar if ar_overkatalog(sokvag, session, ar_fil)]
    skal_for_over = f"{over[0]} {HAR_SKYDDAT_UNDER_SIG}" if over else None
    return forsta_skalet([skal_for_skyddade(sokvagar, session), skal_for_over])


# --- Tolka kommandot ------------------------------------------------------------------------


def fran_forsta_bevakade(enkelt: list[str]) -> list[str]:
    """Kommandot från det första program som har en regel. Tomt om inget har det."""
    platser = [plats for plats, ett in enumerate(enkelt) if os.path.basename(ett) in BEVAKADE]
    return enkelt[platser[0] :] if platser else []


def karnan(enkelt: list[str]) -> list[str]:
    """Kommandot utan variabler och förled, till exempel `git clean` i `sudo -n git clean`."""
    utan = utan_variabler(enkelt)
    return fran_forsta_bevakade(utan[1:]) if program(utan) in FORLED else utan


def texter_i_andra_skal(enkelt: list[str]) -> list[str]:
    """Text som körs som egna kommandon: `$(...)` och backtick, `bash -c` och `eval`.

    Ett kommando mellan backtick kan vara delat på flera ord. Därför prövas hela kommandot
    en gång till, med `$(` och backtick som skiljetecken.
    """
    hela = " ".join(enkelt)
    texter = [hela.replace("$(", " ; ").replace("`", " ; ")] if "$(" in hela or "`" in hela else []
    texter.extend(texter_till_skal(enkelt))
    karna = karnan(enkelt)
    if program(karna) == "eval":
        texter.append(" ".join(karna[1:]))
    return texter


def enkla_kommandon(kommando: str) -> list[list[str]] | None:
    """Alla enkla kommandon i texten, också de som körs i ett annat skal. None om något
    inte går att tolka."""
    ko = [kommando]
    resultat: list[list[str]] = []
    while ko:
        alla_ord = ord_i(ko.pop())
        if alla_ord is None:
            return None
        for enkelt in dela(alla_ord):
            resultat.append(enkelt)
            ko.extend(texter_i_andra_skal(enkelt))
            orden = som_i_skalet(enkelt)
            ko.extend(texter_i_andra_skal(orden) if orden != enkelt else [])
    return resultat


# --- Flytta och kopiera ---------------------------------------------------------------------


def aldrig_en_fil(_hel: Path) -> bool:
    """För `ln`, där ett namn direkt i `specs/` alltid räknas som en överkatalog."""
    return False


def som_kallan(kallan: str, session: Session, ar_fil: ProvarFil) -> ProvarFil:
    """Källan avgör om det blir en vanlig fil på platsen den hamnar på."""
    blir_fil = all(ar_fil(hel) for hel in hela_sokvagar(kallan, session))
    return lambda _hel: blir_fil


def skal_for_namnet(kallan: str, namnet: str, session: Session, ar_fil: ProvarFil) -> str | None:
    """Skälet att neka namnet som källan får i ett mål som är en katalog."""
    return skal_for_hela([namnet], session, som_kallan(kallan, session, ar_fil))


def skal_for_malet(kallan: str, malet: str, session: Session, ar_fil: ProvarFil) -> str | None:
    """Skälet att neka målet som källans nya namn. Varje hel sökväg som målet kan bli prövas för
    sig: den nekas när den saknas som katalog på disk och är en överkatalog."""
    blir_fil = som_kallan(kallan, session, ar_fil)
    saknas = [hel for hel in hela_sokvagar(malet, session) if not hel.is_dir()]
    nekas = any(har_skyddat_under_sig(hel, session.projekt, blir_fil) for hel in saknas)
    return f"{malet} {HAR_SKYDDAT_UNDER_SIG}" if nekas else None


def skal_for_nya_namnet(kallan: str, malet: str, session: Session, ar_fil: ProvarFil) -> str | None:
    """Skälet att neka målet när en flagga gör det till källans nya namn, också när det finns.
    Målets egen plats prövas, så en länk prövas där den ligger och inte där den pekar."""
    blir_fil = som_kallan(kallan, session, ar_fil)
    platser = egna_platser(malet, session)
    relativa = [relativt_projektet(hel, session.projekt) for hel in platser]
    if any(SKYDDAT.fullmatch(relativ) for relativ in relativa if relativ is not None):
        return f"{malet} {FRAGA_AGAREN}"
    over = any(har_skyddat_under_sig(hel, session.projekt, blir_fil) for hel in platser)
    nekas = over or monstret_kan_traffa(malet, session, OVERKATALOGERNAS_POSTER)
    return f"{malet} {HAR_SKYDDAT_UNDER_SIG}" if nekas else None


def skal_for_alla(
    namn: str, argument: list[str], session: Session, ar_fil: ProvarFil
) -> str | None:
    """När målet inte går att peka ut prövas alla argument, som källa och som mål."""
    alla = [*malkataloger(argument), *utan_flaggor(argument)]
    utbytta = alla if byter_malet(namn, argument) else []
    nya_namn = [skal_for_nya_namnet(ett, ett, session, ar_fil) for ett in utbytta]
    return forsta_skalet([skal_for_hela(alla, session, ar_fil), *nya_namn])


def skal_for_kopian(namn: str, argument: list[str], session: Session) -> str | None:
    """`cp` och `ln` nekas när de skriver till en skyddad fil, eller när källans namn i målet
    är skyddat eller en överkatalog. En överkatalog som finns får vara målet, utom med en flagga
    som gör målet till källans nya namn. Finns den inte prövas målet som namnet källan får. När
    målet inte går att peka ut prövas alla argument. `namn` är programmet."""
    ar_fil = aldrig_en_fil if namn == "ln" else Path.is_file
    flytt = flytten(namn, argument)
    if flytt is None:
        return skal_for_alla(namn, argument, session, ar_fil)
    namnen = [skal_for_namnet(*paret, session, ar_fil) for paret in flytt.namnen_i_malet]
    paren = itertools.product(flytt.kallorna, flytt.malet)
    malen = [skal_for_malet(*paret, session, ar_fil) for paret in paren]
    nya_namn = [skal_for_nya_namnet(*paret, session, ar_fil) for paret in flytt.nya_namn]
    return forsta_skalet([skal_for_skyddade(flytt.malet, session), *malen, *nya_namn, *namnen])


def skal_for_flytten(namn: str, argument: list[str], session: Session) -> str | None:
    """`mv` och `git mv` prövas som `cp`, och källorna prövas också, eftersom de försvinner."""
    flytt = flytten(namn, argument)
    kallorna = flytt.kallorna if flytt else []
    kopian = skal_for_kopian(namn, argument, session)
    return forsta_skalet([skal_for_hela(kallorna, session), kopian])


# --- Regler för git -------------------------------------------------------------------------


def skal_for_hamtade(sokvagar: list[str], session: Session) -> str | None:
    """Skälet att neka git att hämta sökvägarna från en annan version än HEAD."""
    gits = [f"{sokvag} {GITS_SKRIVNING}" for sokvag in sokvagar if har_gits_skrivning(sokvag)]
    over = [
        f"{sokvag} {FRAN_EN_ANNAN_VERSION}"
        for sokvag in sokvagar
        if ar_overkatalog(sokvag, session)
    ]
    return forsta_skalet([*gits, skal_for_skyddade(sokvagar, session), *over])


def git_skyddade(argument: list[str], session: Session) -> str | None:
    """`git checkout`, `restore`, `apply`, `rm` och `mv` får inte peka på en skyddad fil. `rm`
    och `mv` får inte heller ta bort eller flytta en överkatalog."""
    underkommando = argument[0] if argument else ""
    if underkommando not in GIT_SKRIVER_FILER:
        return None
    sokvagar = utan_flaggor(argument[1:])
    gits = [sokvag for sokvag in sokvagar if har_gits_skrivning(sokvag)]
    if gits:
        return f"{gits[0]} {GITS_SKRIVNING}"
    if underkommando == "mv":
        return skal_for_flytten("git mv", argument[1:], session)
    if underkommando == "rm":
        i_en_fil = har_sokvagar_i_en_fil(argument)
        return SOKVAGAR_I_EN_FIL if i_en_fil else skal_for_hela(sokvagar, session)
    return skal_for_skyddade(sokvagar, session)


def i_gits_katalog(enkelt: list[str], session: Session) -> Session:
    """Sessionen i katalogen som `git -C <katalog>` pekar på. Flaggan kan stå flera gånger
    före underkommandot, och varje gång räknas från den förra."""
    fore = enkelt[: len(enkelt) - len(git_argument(enkelt))]
    for plats in [plats for plats, ett in enumerate(fore[:-1]) if ett == "-C"]:
        session = i_katalogen(fore[plats + 1], session)
    return dataclasses.replace(session, i_git=True)


def regel_git(enkelt: list[str], session: Session) -> str | None:
    argument = git_argument(enkelt)
    underkommando = argument[0] if argument else ""
    forstorande = GIT_REGLER.get(underkommando)
    i_git = i_gits_katalog(enkelt, session)
    hamtade = fran_en_annan_version(underkommando, argument[1:])
    return forsta_skalet(
        [
            forstorande(argument[1:]) if forstorande else None,
            git_skyddade(argument, i_git),
            skal_for_hamtade(hamtade, i_git),
        ]
    )


# --- Regler för andra program ---------------------------------------------------------------


def regel_rm(enkelt: list[str], session: Session) -> str | None:
    mal = utan_flaggor(enkelt[1:])
    if ALLA_SOKVAGAR in mal:
        return KLAMRARNA
    rekursivt = "--recursive" in enkelt or bool(set(korta_flaggor(enkelt)) & {"r", "R"})
    if rekursivt and not all(stannar_i_projektet(ett, session) for ett in mal):
        return "rm -r utanför worktreen är inte tillåtet"
    return skal_for_hela(mal, session)


def regel_gh(enkelt: list[str], _session: Session) -> str | None:
    return skal_for_gh(enkelt[1:])


def regel_cdk(enkelt: list[str], _session: Session) -> str | None:
    underkommando = utan_flaggor(enkelt[1:])[:1]
    if underkommando and underkommando[0] not in CDK_UTAN_AWS:
        return "cdk mot AWS är inte tillåtet i en autonom session. Stanna och fråga ägaren"
    return None


def regel_utanfor_sessionen(enkelt: list[str], _session: Session) -> str | None:
    return f"{program(enkelt)} når utanför sessionen och är inte tillåtet i en autonom session"


def regel_skriver_filer(enkelt: list[str], session: Session) -> str | None:
    argument = enkelt[1:]
    return skal_for_skyddade([*malkataloger(argument), *utan_flaggor(argument)], session)


def regel_installerar(enkelt: list[str], session: Session) -> str | None:
    """`install` prövas som `cp`, och en skyddad fil får inte heller vara källan. Med `-d` är alla
    argument kataloger som skapas."""
    skyddade = regel_skriver_filer(enkelt, session)
    if skapar_kataloger(enkelt[1:]):
        return skyddade
    return forsta_skalet([skyddade, skal_for_kopian("install", enkelt[1:], session)])


def regel_kopierar(enkelt: list[str], session: Session) -> str | None:
    return skal_for_kopian(program(enkelt), enkelt[1:], session)


def regel_flyttar(enkelt: list[str], session: Session) -> str | None:
    return skal_for_flytten("mv", enkelt[1:], session)


def regel_skriver_pa_plats(enkelt: list[str], session: Session) -> str | None:
    """`sed -i` och `perl -pi` ändrar filen de läser."""
    if any(PA_PLATS.fullmatch(ett) for ett in enkelt[1:]):
        return skal_for_skyddade(utan_flaggor(enkelt[1:]), session)
    return None


def find_borjar_fel(enkelt: list[str], session: Session) -> str | None:
    """`find` med `-delete` eller `-exec` får bara börja i kataloger utan skyddade filer."""
    flaggor = [plats for plats, ett in enumerate(enkelt) if ett.startswith("-")]
    start = enkelt[1 : flaggor[0]] if flaggor else []
    if start and all(utan_skyddat(ett, session) for ett in start):
        return None
    return (
        "find med -delete eller -exec får bara börja i en katalog i worktreen utan skyddade "
        "filer, till exempel src eller tests"
    )


def find_kor(enkelt: list[str], session: Session) -> str | None:
    """Kommandot efter `-exec` prövas med samma regler som om det stod för sig.

    `-execdir` kör kommandot i katalogen där filen hittades, så hooken vet inte varifrån en
    relativ sökväg räknas. Ett program med en regel nekas därför efter `-execdir`.
    """
    platser = [plats for plats, ett in enumerate(enkelt) if ett in FIND_SKRIVER - {"-delete"}]
    if len(platser) > 1:
        return "find med mer än ett -exec går inte att pröva. Dela upp det i flera kommandon"
    tolkningar = tolkningar_av_exec(enkelt[platser[0] + 1 :]) if platser else []
    inre = [bevakat for bevakat in map(fran_forsta_bevakade, tolkningar) if bevakat]
    if inre and FIND_KOR_I_FILENS_KATALOG & set(enkelt):
        return f"find -execdir med {program(inre[0])} går inte att pröva. Använd -exec"
    return forsta_skalet(REGLER.get(program(ett), ingen_regel)(ett, session) for ett in inre)


def find_skriver_fil(enkelt: list[str], session: Session) -> str | None:
    """`-fprint`, `-fprintf` och `-fls` skriver till filen som står efter flaggan."""
    filer = [enkelt[plats + 1] for plats, ett in enumerate(enkelt[:-1]) if ett in FIND_SKRIVER_FIL]
    return skal_for_skyddade(filer, session)


def regel_find(enkelt: list[str], session: Session) -> str | None:
    skriver_fil = find_skriver_fil(enkelt, session)
    if not FIND_SKRIVER & set(enkelt):
        return skriver_fil
    return forsta_skalet([skriver_fil, find_borjar_fel(enkelt, session), find_kor(enkelt, session)])


def regel_cd(enkelt: list[str], _session: Session) -> str | None:
    """`cd -`, `popd` och ett mål med en variabel eller jokertecken går inte att följa. Då vet
    hooken inte varifrån de följande sökvägarna räknas."""
    gar_att_folja = program(enkelt) in BYTER_KATALOG and not any(
        ett == "-" or "$" in ett or "`" in ett or har_jokertecken(ett) for ett in enkelt[1:]
    )
    if gar_att_folja:
        return None
    return (
        "cd -, popd och cd till en variabel eller ett jokertecken går inte att följa. Skriv "
        "katalogen som den är, eller stanna och fråga ägaren"
    )


REGLER: dict[str, Regel] = {
    "git": regel_git,
    "rm": regel_rm,
    "find": regel_find,
    **dict.fromkeys(BYTER_KATALOG | {"popd"}, regel_cd),
    "gh": regel_gh,
    "cdk": regel_cdk,
    **dict.fromkeys(UTANFOR_SESSIONEN, regel_utanfor_sessionen),
    **dict.fromkeys(SKRIVER_FILER, regel_skriver_filer),
    **dict.fromkeys(KOPIERAR, regel_kopierar),
    "install": regel_installerar,
    "mv": regel_flyttar,
    **dict.fromkeys(SKRIVER_PA_PLATS, regel_skriver_pa_plats),
}
BEVAKADE = frozenset(REGLER) | SKAL | {"eval"}


def ingen_regel(_enkelt: list[str], _session: Session) -> str | None:
    return None


def efter_cd(enkelt: list[str], session: Session) -> Session:
    """Sessionen efter kommandot. `cd` och `pushd` byter katalog för kommandona som följer.
    Utan mål går `cd` till hemkatalogen."""
    karna = utan_variabler(enkelt)
    if program(karna) not in BYTER_KATALOG:
        return session
    mal = utan_flaggor(karna[1:])
    return i_katalogen(mal[0] if mal else "~", session)


def skal_for_klamrar(enkelt: list[str]) -> str | None:
    """Klamrar som inte går att pröva får inte stå där programmet står. Efter ett förled, till
    exempel `env`, kan det vara vilket ord som helst utan blanksteg."""
    utan = utan_variabler(enkelt)
    kan_vara_program = utan if program(utan) in FORLED else utan[:1]
    utan_blanksteg = [ett for ett in kan_vara_program if not re.search(r"\s", ett)]
    return KLAMRARNA if ALLA_SOKVAGAR in expanderade(utan_blanksteg) else None


def skal_for_delat_find(enkelt: list[str]) -> str | None:
    """Ord som `-exec`, `-delete` och `-fprint` utan ett `find` före dem.

    Ett `find` ska inte delas vid `\\;` (se `for_tolken` i `scripts/agentkedja.py`).
    Skulle det ändå delas har den andra delen ingen regel, så den nekas här, också när ett
    annat `find` står längre in i den.
    """
    ord_fran_find = [plats for plats, ett in enumerate(enkelt) if ett in FIND_ORD]
    find = [plats for plats, ett in enumerate(enkelt) if os.path.basename(ett) == "find"]
    utan_find_fore = bool(ord_fran_find) and ord_fran_find[0] < min(find, default=len(enkelt))
    return DELAT_FIND if utan_find_fore else None


# --- Frågan till ägaren ---------------------------------------------------------------------


def ar_worktreens_skript(sokvag: str, session: Session) -> bool:
    """Sant om sökvägen är `scripts/agentskydd.py` i worktreen, från varje katalog som
    kommandot kan stå i."""
    return set(i_projektet(sokvag, session)) == {SKRIPT_I_WORKTREEN}


def fragan_i(enkelt: list[str], session: Session) -> str:
    """Frågan i `python3 scripts/agentskydd.py fraga '<frågan>'`. Tom text för allt annat,
    också när kommandot har variabler framför eller flaggor till python."""
    ar_fraga = (
        len(enkelt) > 3
        and enkelt[0] in PYTHON
        and ar_worktreens_skript(enkelt[1], session)
        and enkelt[2] == "fraga"
    )
    return " ".join(enkelt[3:]) if ar_fraga else ""


def fragan_i_anropet(anrop: Mapping[str, Any], session: Session) -> str:
    """Frågan till ägaren i ett Bash-anrop, eller tom text. Kedjan följs som när anropet
    prövas, så att ett `cd` före `&&` flyttar katalogen som frågan räknas från."""
    indata = anrop.get("tool_input")
    if anrop.get("tool_name") != "Bash" or not isinstance(indata, dict):
        return ""
    kommando = str(indata.get("command", ""))
    fragor = []
    kedjan = Kedjan(session, session)
    for enkelt, platsen in med_platserna(enkla_kommandon(kommando) or [], ord_i(kommando) or []):
        fragor.append(fragan_i(enkelt, kedjan.nu))
        kedjan = efter_kommandot(kedjan, enkelt, platsen, efter_cd)
    return next((fraga for fraga in fragor if fraga), "")


# --- Tidsgränsen ----------------------------------------------------------------------------


def lamnar_over(karna: list[str]) -> bool:
    """Sant för kommandona som får köras när tiden är slut. `cat` behövs för ett
    commit-meddelande i en heredoc."""
    namn = program(karna)
    if namn == "git":
        return git_argument(karna)[:1] in [[ett] for ett in sorted(GIT_LAMNAR_OVER)]
    return namn == "cat" or karna[:2] == ["gh", "api"]


def skal_for_tiden(enkelt: list[str], session: Session) -> str | None:
    """Efter 30 minuter tillåts bara det som lämnar över och kommandot `fraga`. Frågan
    prövas på hela kommandot, så att variabler framför den inte godtas."""
    far_koras = lamnar_over(karnan(enkelt)) or bool(fragan_i(enkelt, session))
    if session.tiden_ar_slut and not far_koras:
        return TIDEN_AR_SLUT
    return None


# --- Anropet --------------------------------------------------------------------------------


def skal_for_orden(orden: list[str], session: Session) -> str | None:
    """Skälet att neka programmet med de här argumenten."""
    karna = karnan(orden)
    regel = REGLER.get(program(karna), ingen_regel)
    return forsta_skalet(
        [skal_for_beroenden(orden), skal_for_delat_find(orden), regel(karna, session)]
    )


def skal_att_neka_kommando(enkelt: list[str], session: Session) -> str | None:
    """Skälet att neka ett enkelt kommando, eller None om det får köras. Orden prövas utan
    omdirigeringar, både som de är skrivna och med klamrarna ersatta som i skalet. Hooken vet
    inte om klamrarna står i citattecken."""
    malen = omdirigeringar(enkelt)
    orden = utan_omdirigeringar(enkelt)
    return forsta_skalet(
        [
            skal_for_tiden(enkelt, session),
            skal_for_skyddade([*malen, *expanderade(malen)], session),
            skal_for_klamrar(orden),
            skal_for_orden(orden, session),
            skal_for_orden(som_i_skalet(orden), session),
        ]
    )


def skal_att_neka_bash(kommando: str, session: Session) -> str | None:
    kommandon = enkla_kommandon(kommando)
    if kommandon is None:
        return OTOLKBART
    skal = []
    kedjan = Kedjan(session, session)
    for enkelt, platsen in med_platserna(kommandon, ord_i(kommando) or []):
        skal.append(skal_att_neka_kommando(enkelt, kedjan.nu))
        orden = utan_omdirigeringar(enkelt) or enkelt
        kedjan = efter_kommandot(kedjan, som_i_skalet(orden), platsen, efter_cd)
    if len(kedjan.nu.efter_cd) > FLEST_KATALOGER:
        skal.append("för många cd i ett kommando. Dela upp det i flera anrop")
    return forsta_skalet(skal)


def skal_att_neka_mcp(verktyg: str) -> str | None:
    if verktyg in {f"mcp__codescene__{namn}" for namn in CODESCENE_VERKTYG}:
        return None
    return f"MCP-verktyget {verktyg} är inte tillåtet. Bara CodeScenes granskning är det"


def skal_att_neka_verktyg(verktyg: str, indata: Mapping[str, Any], session: Session) -> str | None:
    """Skälet att neka ett annat verktyg än Bash."""
    if session.tiden_ar_slut:
        return TIDEN_AR_SLUT
    if verktyg.startswith("mcp__"):
        return skal_att_neka_mcp(verktyg)
    if verktyg in LASVERKTYG:
        return None
    return skal_for_skyddade([str(indata[f]) for f in SOKVAGSFALT if f in indata], session)


def skal_for_andras_text(anrop: Mapping[str, Any]) -> str | None:
    """Skälet att neka en annan väg till andras text än skriptet (beslut R9). Punkten sist tas
    bort, eftersom hooken sätter en efter skälet."""
    skal = betrodd_hook.skal_att_neka(anrop)
    return skal.removesuffix(".") if skal else None


def skal_att_neka_anrop(anrop: Mapping[str, Any], session: Session) -> str | None:
    """Skälet att neka verktygsanropet, eller None om det får köras. Sessionens egna regler
    svarar först, så att till exempel `gh pr view` hänvisar till docs/autonomt.md."""
    return skal_enligt_reglerna(anrop, session) or skal_for_andras_text(anrop)


def skal_enligt_reglerna(anrop: Mapping[str, Any], session: Session) -> str | None:
    """Skälet att neka anropet enligt sessionens egna regler."""
    if PROJEKTFEL:
        return f"projektets inställning går inte att läsa ({PROJEKTFEL})"
    if TOLKFEL:
        return f"den fasta tolken går inte att bestämma ({TOLKFEL})"
    verktyg = str(anrop.get("tool_name", ""))
    indata = anrop.get("tool_input")
    if not verktyg or not isinstance(indata, dict):
        return "anropet går inte att läsa"
    if verktyg == "Bash":
        return skal_att_neka_bash(str(indata.get("command", "")), session)
    return skal_att_neka_verktyg(verktyg, indata, session)


# --- Sessionen och hooken -------------------------------------------------------------------


def las_session(anrop: Mapping[str, Any], worktree: str, start: str, nu: float) -> Session | None:
    """Sessionen ur hookkommandots argument, eller None om de inte går att läsa."""
    borjade = starttid(start)
    if not worktree.startswith("/") or borjade is None:
        return None
    rot = Path(worktree).resolve()
    tiden_ar_slut = nu - borjade >= GRANS_MINUTER * 60
    return Session(rot, rot / str(anrop.get("cwd", "")), tiden_ar_slut)


def hookkommando(skriptfil: Path, handelse: str, plats: Plats) -> str:
    """Kommandot som Claude Code kör före varje verktygsanrop (`hook`) eller när sessionen
    vill sluta (`stopp`).

    Worktreen, starttiden och loggen står i kommandot och inte i miljön, eftersom en
    inställningsfil med lägre rang kan ändra hookens miljö med nyckeln `env` (prövat
    2026-12-13). Kommandot svarar 2 om skriptet kraschar eller inte startar, annars hade
    Claude Code släppt igenom.
    """
    delar = [FASTA_TOLKEN, *PYTHONFLAGGOR, str(skriptfil), handelse]
    return f"{shlex.join([*delar, *dataclasses.astuple(plats)])} || exit {NEKA}"


def installningar(skriptfil: Path, plats: Plats) -> dict[str, Any]:
    """Inställningarna som starten ger Claude Code med `--settings`.

    `disableAllHooks` sätts här, eftersom en fil med lägre rang annars kan stänga av hookarna
    (prövat 2026-12-13). `permissions.deny` gäller i alla behörighetslägen och beror inte på
    skriptet.
    """
    hook = {
        "type": "command",
        "command": hookkommando(skriptfil, "hook", plats),
        "timeout": HOOK_TIDSGRANS,
    }
    stopp = {
        "type": "command",
        "command": hookkommando(skriptfil.with_name(STOPPSKRIPT), "stopp", plats),
        "timeout": STOPP_TIDSGRANS,
    }
    return {
        "disableAllHooks": False,
        "hooks": {
            "PreToolUse": [{"matcher": "*", "hooks": [hook]}],
            "Stop": [{"hooks": [stopp]}],
        },
        "permissions": {
            "deny": [f"Bash({namn} *)" for namn in ("gh pr merge", *sorted(UTANFOR_SESSIONEN))]
        },
    }


def skal_och_fraga(anrop: Mapping[str, Any], session: Session) -> tuple[str | None, str]:
    """Skälet att neka anropet, och frågan till ägaren i ett anrop som får köras. De delar på
    tiden, och ett anrop som tar för lång tid att pröva nekas."""
    try:
        with tidsgrans(PROVNING_TIDSGRANS):
            skal = skal_att_neka_anrop(anrop, session)
            return skal, "" if skal else fragan_i_anropet(anrop, session)
    except TogForLangTid:
        return TOG_FOR_LANG_TID, ""


def provar_anropet(plats: Plats) -> int:
    """Hooken: läser anropet på standard in och svarar 0 för att tillåta eller 2 för att neka."""
    anrop = las_anrop()
    session = las_session(anrop, plats.worktree, plats.start, time.time())
    skal, fraga = skal_och_fraga(anrop, session) if session else (OLASLIG_SESSION, "")
    raden = rad(anrop, str(anrop.get("tool_name", "")), skal is None, skal or "")
    if skal is None:
        raden["fraga"] = fraga
    if not skriv_rad(plats.logg, raden):
        skal = skal or OSKRIVBAR_LOGG
    if skal is None:
        return 0
    print(f"Nekat av agentskyddet: {skal}.", file=sys.stderr)
    return NEKA


# --- Kommandona -------------------------------------------------------------------------------


def skriver_installningarna(worktree: str, logg: str) -> int:
    """Skriver inställningarna för en session som börjar nu. Loggen ska ligga utanför
    worktreen, där sessionens vanliga arbete inte rör den."""
    if not logg.startswith("/") or f"{logg}/".startswith(f"{worktree}/"):
        print("agentskydd: loggen ska vara en hel sökväg utanför worktreen", file=sys.stderr)
        return NEKA
    if TOLKFEL:
        print(f"agentskydd: {TOLKFEL}", file=sys.stderr)
        return NEKA
    plats = Plats(worktree, str(int(time.time())), logg)
    print(json.dumps(installningar(Path(__file__).resolve(), plats)))
    return 0


def visar_fragan(delar: list[str]) -> int:
    """Kommandot `fraga`. Hooken, som ser anropet, skriver frågan i revisionsspåret."""
    print(f"Fråga till ägaren: {' '.join(delar)}\n{EFTER_FRAGAN}")
    return 0


ANVANDNING = (
    "agentskydd: installningar <worktree> <logg> | betrodda <worktree>"
    " | hook <worktree> <start> <logg> | fraga <frågan>"
)


# Antalet argument efter varje kommando. `fraga` tar ett eller flera.
ANTAL_ARGUMENT = {"hook": 3, "installningar": 2, "betrodda": 1}


def har_ratt_argument(kommando: str, rest: list[str]) -> bool:
    """Om kommandot finns och har rätt antal argument."""
    if kommando == "fraga":
        return bool(rest)
    return len(rest) == ANTAL_ARGUMENT.get(kommando)


def main(argument: list[str]) -> int:
    """`installningar` skriver inställningarna, `betrodda` sessionens `.claude.json`, `hook`
    prövar ett anrop och `fraga` visar en fråga till ägaren. Allt annat nekas, så att en
    felskriven hook inte släpper igenom något."""
    kommando = argument[0] if argument else ""
    rest = argument[1:]
    if not har_ratt_argument(kommando, rest):
        print(ANVANDNING, file=sys.stderr)
        return NEKA
    if kommando == "hook":
        return provar_anropet(Plats(*rest))
    if kommando == "installningar":
        return skriver_installningarna(*rest)
    if kommando == "betrodda":
        return skriver_betrodda(rest[0])
    return visar_fragan(rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
