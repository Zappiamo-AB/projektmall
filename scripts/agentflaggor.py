"""Flaggorna och målen i ett kommando, för hooken i en autonom session (`scripts/agentskydd.py`,
beslut R6).

`cp` och `ln` skriver bara till målet, så en skyddad fil får vara källan (ägarens beslut
2026-12-20). `mv` ändrar också källan. Målet är det sista argumentet. Är det en katalog hamnar
källornas namn i den, så de räknas också. `ln` med bara en källa skriver länken i katalogen som
kommandot står i. Med en flagga som tar ett värde (`-t`, `-S`, `--target-directory`, `--suffix`)
går målet inte att peka ut, och då prövar hooken alla argument.

`git checkout`, `git reset` och `git restore` kan hämta sökvägar från en annan version. Vilka det
är läses ur argumenten (`fran_en_annan_version`). `GIT_REGLER` nekar det som förstör arbete eller
historik, `skal_for_beroenden` det som ändrar beroendena och `skal_for_gh` det som `gh` inte får
göra. Alla tre avgörs av argumenten.

- **Innehållet i en katalog**: en källa till `cp` som slutar på `/`, `.` eller `..`, eller vars
  sista led är ett mönster som kan träffa `.` eller `..`. Regeln beror varken på plattformen
  eller på vad katalogen innehåller.
- **Målet självt**: med `-T` och `--no-target-directory` (`mv`, `cp`, `ln`), `-h` (`mv`, `ln`) och
  `-n`, `-F` och `--no-dereference` (`ln`) är målet källans nya namn, också när det finns.

Skriptet använder bara standardbiblioteket och körs med Homebrews Python i versionen i
`.python-version` (beslut R1).
"""

# Skripten kräver lägst Pythonversionen i .python-version (beslut R1).
from __future__ import annotations

import fnmatch
import os
import re
from collections.abc import Callable
from dataclasses import dataclass

KORT_FLAGGA = re.compile(r"-[A-Za-z]+")
# Målkatalogen direkt efter flaggan: `--target-directory=x`, `--target=x`, `-tx` och `-rtx`.
MALKATALOG = re.compile(r"(?:--t[^=]*=|-[A-Za-z]*?t)(.+)", re.DOTALL)
KOPIERAR = frozenset({"cp", "ln"})
# Versionen för `git restore`: `--source=x`, `-sx` och `-Wsx`. Utan värde är den nästa ord.
KALLVERSION = re.compile(r"--so[a-z]*(?:=(?P<lang>.*))?|-[A-Za-z]*?s(?P<kort>.*)", re.DOTALL)
GIT_FLAGGOR_MED_VARDE = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace"})
GIT_TVANG = frozenset({"--force", "--force-with-lease", "--force-if-includes", "--mirror"})
GIT_TAR_BORT = frozenset({"--delete", "--prune"})
GIT_HAMTAR = frozenset({"checkout", "restore", "reset"})
SAMMA_VERSION = frozenset({"HEAD", "@"})
PEKAR_PA_KATALOG = frozenset({".", ".."})
KOPIERAR_KORTA_MED_VARDE = frozenset({"t", "S"})
KOPIERAR_LANGA_MED_VARDE = ("--t", "--su")
# Flaggorna som gör målet till källans nya namn. De långa får förkortas, så början räcker.
MALET_SJALVT_KORTA = {"mv": frozenset("Th"), "cp": frozenset("T"), "ln": frozenset("ThnF")}
MALET_SJALVT_LANGA = {"mv": ("--no-t",), "cp": ("--no-t",), "ln": ("--no-t", "--no-d")}
# Ett uttryck som `[a-z]`, `[!a]` eller `[[:alpha:]_]`.
TECKENMANGD = re.compile(r"\[[!^]?\]?(?:\[[:.=].*?[:.=]\]|[^\]])*\]")
TECKENKLASS = re.compile(r"\[[:.=]")
# `install -d` och `--directory`, också i en klunga. Före `d` står bara flaggor utan värde, så
# att `-odaemon` inte räknas.
SKAPAR_KATALOGER = re.compile(r"-[bcCMpsTUvZ]*d.*|--di[a-z]*")
NPM_ANDRAR = ("install", "i", "add", "uninstall", "un", "rm", "remove")
ANDRAR_BEROENDEN = frozenset(
    {("uv", "add"), ("uv", "remove"), *(("npm", underkommando) for underkommando in NPM_ANDRAR)}
)
NYTT_BEROENDE = "ett ändrat beroende är ägarens beslut. Stanna och fråga ägaren"
GH_SKYDDAT = ("graphql", "rulesets", "secrets", "/merge")
RECEPTEN = "bara gh api fungerar i en autonom session, se recepten i docs/autonomt.md"


def utan_flaggor(argument: list[str]) -> list[str]:
    return [ett for ett in argument if not ett.startswith("-")]


def korta_flaggor(argument: list[str]) -> str:
    """Bokstäverna i alla korta flaggor, så att `-uf` räknas som både `-u` och `-f`."""
    return "".join(ett[1:] for ett in argument if KORT_FLAGGA.fullmatch(ett))


def langa_flaggor(argument: list[str]) -> set[str]:
    """De långa flaggorna utan värde, så att `--force-with-lease=gren` räknas som flaggan."""
    return {ett.split("=")[0] for ett in argument if ett.startswith("--")}


def malkataloger(argument: list[str]) -> list[str]:
    """Målkatalogerna som står i samma ord som flaggan."""
    traffar = [MALKATALOG.fullmatch(ett) for ett in argument]
    return [traff[1] for traff in traffar if traff]


def har_flagga_med_varde(argument: list[str]) -> bool:
    """Sant om `mv`, `cp` eller `ln` har en flagga som tar ett värde och kan flytta målet."""
    korta = KOPIERAR_KORTA_MED_VARDE & set(korta_flaggor(argument))
    langa = [ett for ett in langa_flaggor(argument) if ett.startswith(KOPIERAR_LANGA_MED_VARDE)]
    return any((korta, langa, malkataloger(argument)))


def _namnet(sokvag: str) -> str:
    return os.path.basename(sokvag.rstrip("/"))


@dataclass(frozen=True)
class Flytt:
    """Sökvägarna i ett `mv`, `cp` eller `ln`."""

    kallorna: list[str]
    malet: list[str]  # tomt när `ln` bara har en källa
    # Varje källa och dess namn i målet, som gäller när målet är en katalog.
    namnen_i_malet: list[tuple[str, str]]
    # Varje källa och målet som en flagga gör till dess nya namn. Tomt utan en sådan flagga.
    nya_namn: list[tuple[str, str]]


def byter_malet(namn: str, argument: list[str]) -> bool:
    """Sant om en flagga gör målet till källans nya namn, också när målet är en katalog."""
    korta = MALET_SJALVT_KORTA.get(namn, frozenset()) & set(korta_flaggor(argument))
    borjan = MALET_SJALVT_LANGA.get(namn, ())
    return bool(korta) or any(ett.startswith(borjan) for ett in langa_flaggor(argument))


def _som_fnmatch(mangd: re.Match[str]) -> str:
    """Skalets `[^a]` är `[!a]` i fnmatch. En teckenklass finns inte där och blir `?`."""
    text = mangd.group()
    if TECKENKLASS.search(text, 1):
        return "?"
    return f"[!{text[2:]}" if text.startswith("[^") else text


def _ar_innehallet(kallan: str) -> bool:
    """Sant för `src/.`, `src/..`, `src/` och `src/.*`, där `cp` kopierar innehållet i katalogen.
    Som i skalet träffar ett mönster `.` och `..` bara när det börjar med punkt."""
    sista = kallan.rpartition("/")[2]
    if not sista.startswith("."):
        return not sista
    monstret = TECKENMANGD.sub(_som_fnmatch, sista)
    return any(fnmatch.fnmatchcase(namnet, monstret) for namnet in PEKAR_PA_KATALOG)


def _namnet_i_malet(namn: str, kallan: str) -> str:
    """Källans namn i målet, eller tom text. När `cp` kopierar innehållet i en katalog kan
    namnen vara vilka som helst, alltså `*`."""
    if namn == "cp" and _ar_innehallet(kallan):
        return "*"
    namnet = _namnet(kallan)
    return "" if namnet in PEKAR_PA_KATALOG else namnet


def flytten(namn: str, argument: list[str]) -> Flytt | None:
    """Källorna och målet för `mv`, `cp`, `ln` eller `git mv`, eller None när målet inte går att
    peka ut. `namn` är programmet.

    `.` och `..` ger inget namn i målet, utom för `cp`, som kopierar innehållet.
    """
    if har_flagga_med_varde(argument):
        return None
    operander = utan_flaggor(argument)
    delning = max(len(operander) - 1, 1)
    kallorna, malet = operander[:delning], operander[delning:]
    med_namn = [(kallan, _namnet_i_malet(namn, kallan)) for kallan in kallorna]
    namnen = [(kallan, os.path.join(*malet, namnet)) for kallan, namnet in med_namn if namnet]
    # Utan mål är det nya namnet källans namn i katalogen som kommandot står i.
    nya_namn = [(kallan, malet[0]) for kallan in kallorna] if malet else namnen
    return Flytt(kallorna, malet, namnen, nya_namn if byter_malet(namn, argument) else [])


def git_argument(enkelt: list[str]) -> list[str]:
    """Underkommandot och dess argument, utan gits egna flaggor före det (`-C`, `-c`)."""
    rest = enkelt[1:]
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] in GIT_FLAGGOR_MED_VARDE else rest[1:]
    return rest


def tvingar_push(argument: list[str]) -> bool:
    tvang = GIT_TVANG & langa_flaggor(argument) or "f" in korta_flaggor(argument)
    return bool(tvang) or any(ett.startswith("+") for ett in argument)


def push_tar_bort(argument: list[str]) -> bool:
    tar_bort = GIT_TAR_BORT & langa_flaggor(argument) or "d" in korta_flaggor(argument)
    return bool(tar_bort) or any(ett.startswith(":") for ett in argument)


def git_reset(argument: list[str]) -> str | None:
    if "--hard" in argument:
        return "git reset --hard förstör ändringar som inte är incheckade"
    return None


def git_clean(_argument: list[str]) -> str | None:
    return "git clean tar bort filer som inte går att få tillbaka"


def git_push(argument: list[str]) -> str | None:
    if tvingar_push(argument):
        return "git push med tvång skriver över historiken på GitHub"
    if push_tar_bort(argument):
        return "git push som tar bort en gren på GitHub är inte tillåtet"
    return None


def git_branch(argument: list[str]) -> str | None:
    korta = korta_flaggor(argument)
    langa = langa_flaggor(argument)
    tar_bort = "d" in korta or "--delete" in langa
    tvingar = "f" in korta or "--force" in langa
    tar_bort_med_tvang = tar_bort and tvingar
    if "D" in korta or tar_bort_med_tvang:
        return "git branch -D tar bort en gren som inte är mergad. Använd -d"
    return None


def git_stash(argument: list[str]) -> str | None:
    if argument[:1] in (["list"], ["show"]):
        return None
    return "git stash delas med andra worktrees. Gör en commit i stället"


GIT_REGLER: dict[str, Callable[[list[str]], str | None]] = {
    "reset": git_reset,
    "clean": git_clean,
    "push": git_push,
    "branch": git_branch,
    "stash": git_stash,
}


def skapar_kataloger(argument: list[str]) -> bool:
    """Sant för `install -d`, där alla argument är kataloger som skapas."""
    return any(SKAPAR_KATALOGER.fullmatch(ett) for ett in argument)


def har_sokvagar_i_en_fil(argument: list[str]) -> bool:
    """Sant om git läser sökvägarna ur en fil (`--pathspec-from-file`, som får förkortas)."""
    return any(ett.startswith("--pathspec-fr") for ett in argument)


def _galler_hela_worktreen(flaggor: list[str]) -> bool:
    """Sant när git inte får sökvägarna som argument: de står i en fil, eller väljs med `-p`."""
    valjer = "p" in korta_flaggor(flaggor) or any(ett.startswith("--patc") for ett in flaggor)
    return valjer or har_sokvagar_i_en_fil(flaggor)


def _kallversioner(argument: list[str]) -> list[str]:
    """Versionerna som `git restore` hämtar från. Utan `--source` är det indexet eller HEAD."""
    versioner = []
    for plats, ett in enumerate(argument):
        traff = KALLVERSION.fullmatch(ett)
        if traff:
            nasta = "".join(argument[plats + 1 : plats + 2])
            versioner.append(traff["lang"] or traff["kort"] or nasta)
    return versioner


def _hamtade(fria: list[str], sokvagar: list[str]) -> tuple[list[str], list[str]]:
    """Versionen och sökvägarna för `git checkout` och `reset`, som har versionen först. Utan
    `--` kan det första ordet vara en sökväg, men finns det fler räknas det som en version."""
    har_sokvagar = bool(sokvagar) or len(fria) > 1
    return (fria[:1], [*fria[1:], *sokvagar]) if har_sokvagar else ([], [])


def fran_en_annan_version(underkommando: str, argument: list[str]) -> list[str]:
    """Sökvägarna som `git checkout`, `reset` eller `restore` hämtar från en annan version än
    HEAD och indexet. `checkout -b` byter gren och hämtar inget."""
    delning = argument.index("--") if "--" in argument else len(argument)
    fore, sokvagar = argument[:delning], argument[delning + 1 :]
    byter_gren = underkommando == "checkout" and bool({"b", "B"} & set(korta_flaggor(fore)))
    if underkommando not in GIT_HAMTAR or byter_gren:
        return []
    # `-` är grenen som var utcheckad förut.
    fria = [ett for ett in fore if ett == "-" or not ett.startswith("-")]
    fria += ["."] if _galler_hela_worktreen(fore) else []
    if underkommando == "restore":
        versioner, sokvagar = _kallversioner(fore), [*fria, *sokvagar]
    else:
        versioner, sokvagar = _hamtade(fria, sokvagar)
    return [] if set(versioner) <= SAMMA_VERSION else sokvagar


def skal_for_beroenden(enkelt: list[str]) -> str | None:
    """`uv add` och `npm install <paket>` ändrar beroendena, också bakom `env` eller `sudo`.
    Utan paket installeras bara det som redan står i låsfilen, och det är tillåtet."""
    par = [(os.path.basename(ett), enkelt[plats + 1]) for plats, ett in enumerate(enkelt[:-1])]
    platser = [plats for plats, ett in enumerate(par) if ett in ANDRAR_BEROENDEN]
    andrar = bool(platser) and bool(utan_flaggor(enkelt[platser[0] + 2 :]))
    return NYTT_BEROENDE if andrar else None


def skal_for_gh(argument: list[str]) -> str | None:
    """Av `gh` går bara `gh api`, och inte mot det i `GH_SKYDDAT`."""
    if argument[:2] == ["pr", "merge"]:
        return "agenten mergar aldrig. Ägaren mergar"
    if argument[:1] != ["api"]:
        return RECEPTEN
    # Fält som `-f body=...` och uttryck till `--jq` är text, inte adressen som anropas.
    adresser = [ett for ett in argument if not re.search(r"[\s=]", ett)]
    if any(skyddat in adress for adress in adresser for skyddat in GH_SKYDDAT):
        return "gh api mot rulesets, hemligheter, merge och GraphQL är inte tillåtet"
    return None
