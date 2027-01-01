"""Kontrollerar att commitarna på `main` är merger av PR:er (beslut R5 punkt 6, issue #58).

En commit som inte är mergen av en PR får bara ändra det som *Bocka av* skriver:
`specs/*/tasks.md` och `docs/matt/historik.json`. Rulesetet släpper förbi deploy-nyckeln som
*Bocka av* pushar med, så den som har nyckeln kan pusha vad som helst. Skriptet upptäcker en
sådan commit men hindrar den inte.

Körs av `.github/workflows/kontrollera-main.yml` i en utcheckning av `main` med hela historiken:

    python3 -I scripts/kontrollera_main.py

Miljön har `GITHUB_REPOSITORY`, `GH_TOKEN` med läsrätt och `KONTROLLERA_MAIN_FRAN`, startpunktens
fullständiga SHA. Startpunkten och allt före den kontrolleras inte. Är den tom börjar kontrollen
vid rotcommiten.

Utfallet är 0 när inget otillåtet hittas, 1 när en commit är otillåten och 2 när kontrollen inte
gick att göra. Otillåtna commits skrivs ut när de hittas, alltså också före ett fel.

Skriptet använder bara standardbiblioteket.
"""

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Any

GRONT, ROTT, GICK_INTE = 0, 1, 2

TILLATNA_FILER = re.compile(r"specs/[^/]+/tasks\.md|docs/matt/historik\.json")
FULLSTANDIG_SHA = re.compile(r"[0-9a-f]{40}")
ANTAL = 50  # så många av commitarna som ändrar annat än de tillåtna filerna kontrolleras
GITHUBS_KONTO = "web-flow"  # committer i de commits som GitHub själv skapar

# Hela kedjan av första föräldrar, den senaste först. Filerna räknas mot den första föräldern, och
# i rotcommiten mot ett tomt träd. Ett namnbyte ger båda namnen. Med `-z` skriver git filnamnen
# som de är. Formatet börjar med ett nolltecken, så att två i rad skiljer commitarna åt.
GIT_LOG = (
    *("git", "-c", "log.showRoot=true", "log", "--first-parent", "--diff-merges=first-parent"),
    *("--no-renames", "--ignore-submodules=none", "--name-only", "-z", "--format=%x00%H"),
    *("refs/heads/main", "--"),
)

# Tecknen som inte skrivs ut som de är. Kommandon till Actions skrivs `::kommando::` eller
# `##[kommando]`, så `:` och `[` är med bland dem.
SKRIVS_SOM_KOD = re.compile(r"[^\w ./-]")


class Kontrollfel(Exception):
    """Kontrollen gick inte att göra."""


@dataclass(frozen=True)
class Commit:
    """En commit på `main`. `otillatna` är filerna som bara mergen av en PR får ändra."""

    sha: str
    otillatna: list[str]


def _kor(*kommandot: str) -> bytes:
    try:
        return subprocess.run(kommandot, check=True, capture_output=True).stdout
    except subprocess.CalledProcessError as fel:
        skalet = " ".join(fel.stderr.decode(errors="replace").split())
        raise Kontrollfel(f"{kommandot[0]} gav fel: {skalet}") from fel
    except OSError as fel:
        raise Kontrollfel(f"{kommandot[0]} gick inte att köra: {fel}") from fel


# --- Commitarna på main ---------------------------------------------------------------


def _commiten(posten: str) -> Commit:
    """Posten är SHA och filerna, med nolltecken emellan och en radbrytning före den första."""
    sha, _, filerna = posten.partition("\0")
    if not FULLSTANDIG_SHA.fullmatch(sha):
        raise Kontrollfel("svaret från git log gick inte att läsa")
    namnen = filerna.removeprefix("\n").split("\0") if filerna else []
    return Commit(sha, [namn for namn in namnen if not TILLATNA_FILER.fullmatch(namn)])


def _kedjan() -> list[Commit]:
    texten = _kor(*GIT_LOG).decode("utf-8", errors="surrogateescape")
    return [_commiten(posten) for posten in texten.strip("\0").split("\0\0")]


def _efter_startpunkten(kedjan: list[Commit], startpunkten: str) -> list[Commit]:
    if not startpunkten:
        return kedjan
    if not FULLSTANDIG_SHA.fullmatch(startpunkten):
        raise Kontrollfel("KONTROLLERA_MAIN_FRAN är inte en fullständig SHA med 40 tecken")
    shas = [commit.sha for commit in kedjan]
    if startpunkten not in shas:
        raise Kontrollfel("KONTROLLERA_MAIN_FRAN finns inte i kedjan av första föräldrar på main")
    return kedjan[: shas.index(startpunkten)]


# --- Mergen av en PR ------------------------------------------------------------------


def _fran_api(andpunkten: str) -> Any:
    repot = os.environ.get("GITHUB_REPOSITORY", "")
    try:
        return json.loads(_kor("gh", "api", f"repos/{repot}/{andpunkten}"))
    except ValueError as fel:
        raise Kontrollfel(f"svaret från {andpunkten} gick inte att läsa") from fel


def _mergades_med(pr: dict[str, Any], sha: str) -> bool:
    """PR:en är mergad mot `main` med commiten. Är commiten PR:ens egen senaste har den pushats
    direkt, eftersom GitHub skapar en ny commit vid mergen."""
    return (
        pr["merged_at"] is not None
        and pr["base"]["ref"] == "main"
        and pr["merge_commit_sha"] == sha
        and pr["head"]["sha"] != sha
    )


def _skapades_av_github(svaret: dict[str, Any]) -> bool:
    """Kontot prövas, inte namnet i git, som vem som helst kan skriva."""
    kontot = (svaret["committer"] or {}).get("login")
    return svaret["commit"]["verification"]["verified"] is True and kontot == GITHUBS_KONTO


def _ar_mergen_av_en_pr(sha: str) -> bool:
    try:
        prerna = _fran_api(f"commits/{sha}/pulls?per_page=100")
        if not any(_mergades_med(pr, sha) for pr in prerna):
            return False
        return _skapades_av_github(_fran_api(f"commits/{sha}"))
    except (AttributeError, KeyError, TypeError) as fel:
        raise Kontrollfel(f"svaret från API:t om {sha} har en oväntad form") from fel


# --- Kommandot ------------------------------------------------------------------------


def _utskrivbart(filen: str) -> str:
    """Filnamnet utan tecken som kan ge en egen rad eller ett kommando till Actions."""
    return SKRIVS_SOM_KOD.sub(lambda traffen: f"\\u{{{ord(traffen[0]):x}}}", filen)


def _skriv_ut(commit: Commit) -> None:
    print(f"Otillåten commit: {commit.sha} är inte mergen av en PR och ändrar")
    for filen in commit.otillatna:
        print(f"  - {_utskrivbart(filen)}")


def _kontrollera() -> int:
    commitarna = _efter_startpunkten(_kedjan(), os.environ.get("KONTROLLERA_MAIN_FRAN", ""))
    att_prova = [commit for commit in commitarna if commit.otillatna][:ANTAL]
    utfallet = GRONT
    for commit in att_prova:
        if not _ar_mergen_av_en_pr(commit.sha):
            _skriv_ut(commit)
            utfallet = ROTT
    print(f"Kontrollerade commits som ändrar annat än det Bocka av skriver: {len(att_prova)}.")
    return utfallet


def main() -> int:
    try:
        return _kontrollera()
    except Kontrollfel as fel:
        sys.stdout.flush()
        print(f"Kontrollen gick inte att göra: {fel}", file=sys.stderr)
        return GICK_INTE


if __name__ == "__main__":
    sys.exit(main())
