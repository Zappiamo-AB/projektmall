"""Avgör om bara dokument har ändrats sedan PR:en senast var grön (beslut R8 punkt 8, issue #85).

Körs av jobbet *Projektets kontroller* i `.github/workflows/ci.yml`, i en utcheckning med hela
historiken, före `make check`:

    python3 scripts/dokumentandring.py

Är svaret ja kör jobbet `make check-dok` i stället för `make check`. Skriptet jämför PR:ens
senaste commit med den senaste tidigare commiten i PR:en där jobbet blev grönt och steget
`make check` kördes och blev grönt. Går det inte att avgöra är svaret nej, så att allt körs.

Miljön har `GITHUB_EVENT_NAME`, `GITHUB_REPOSITORY`, `GH_TOKEN` med rätten `actions: read`,
`BAS_SHA`, `HEAD_SHA` och `HEAD_GREN` från PR:en, och `GITHUB_OUTPUT` och `GITHUB_STEP_SUMMARY`.

Utdata är `dokument` (`ja` eller `nej`), `gron` (den gröna commiten) och `korning` (dess körning).
De två sista är tomma när svaret är nej. Skälet står i jobbets sammanfattning. Slutkoden är 0
också när jämförelsen misslyckas.

Skriptet använder bara standardbiblioteket.
"""

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

# Dokumenten: `.md`-filerna i katalogerna, och filerna i roten.
DOKUMENTENS_KATALOGER = ("specs/", "docs/")
DOKUMENTEN_I_ROTEN = frozenset({"CLAUDE.md", "README.md", ".specify/memory/constitution.md"})

ARBETSFLODET = "ci.yml"
JOBBET = "Projektets kontroller"
STEGET = "make check"

MALET_CHECK_DOK = re.compile(r"^check-dok[ \t]*:(?!=)", re.MULTILINE)
FULLSTANDIG_SHA = re.compile(r"[0-9a-f]{40}")
SKRIVS_INTE_UT = re.compile(r"[^\w ./-]")
ANROPETS_GRANS = 60  # sekunder för ett anrop av git eller gh


class HelaKontrollen(Exception):
    """Allt ska köras. Texten är skälet."""


@dataclass(frozen=True)
class Gron:
    """En commit där hela kontrollen var grön, och körningens id."""

    sha: str
    korning: str


def _kor(*kommandot: str) -> str:
    try:
        svaret = subprocess.run(kommandot, check=True, capture_output=True, timeout=ANROPETS_GRANS)
    except subprocess.CalledProcessError as fel:
        skalet = " ".join(fel.stderr.decode(errors="replace").split())
        raise HelaKontrollen(f"{kommandot[0]} gav fel: {skalet}") from fel
    except (OSError, subprocess.SubprocessError) as fel:
        raise HelaKontrollen(f"{kommandot[0]} gick inte att köra: {fel}") from fel
    return svaret.stdout.decode("utf-8", errors="surrogateescape")


# --- Commitarna och filerna i git -----------------------------------------------------


def _commiten_i(variabeln: str) -> str:
    sha = os.environ.get(variabeln, "")
    if not FULLSTANDIG_SHA.fullmatch(sha):
        raise HelaKontrollen(f"{variabeln} är inte en fullständig SHA")
    return sha


def _tidigare_commits(bas: str, head: str) -> list[str]:
    """PR:ens commits före den senaste, den nyaste först, till och med den närmaste mergen.

    En commit bakom en merge är inte med, eftersom det då finns en merge-commit mellan den och den
    senaste. Alla är föregångare till den senaste, så en commit från före en ombasering är inte
    heller med.
    """
    raderna = _kor("git", "rev-list", "--first-parent", "--parents", head, f"^{bas}").splitlines()
    commits = []
    for (_, *foraldrarna), (sha, *_) in pairwise(rad.split() for rad in raderna):
        if len(foraldrarna) > 1:
            break
        commits.append(sha)
    return commits


def _andrade_filer(fran: str, till: str) -> list[str]:
    """Filerna som skiljer. Ett namnbyte ger båda namnen, och en submodul är alltid med."""
    flaggorna = ("-r", "--no-renames", "--ignore-submodules=none", "--name-only", "-z")
    return _kor("git", "diff-tree", *flaggorna, fran, till).split("\0")[:-1]


def _ar_dokument(filen: str) -> bool:
    i_katalogerna = filen.startswith(DOKUMENTENS_KATALOGER) and filen.endswith(".md")
    return i_katalogerna or filen in DOKUMENTEN_I_ROTEN


# --- Körningarna hos GitHub -----------------------------------------------------------


def _fran_api(andpunkten: str, nyckeln: str, **fragan: str) -> list[dict[str, Any]]:
    """Posterna under nyckeln från alla sidor i svaret."""
    adressen = f"repos/{os.environ.get('GITHUB_REPOSITORY', '')}/actions/{andpunkten}"
    fragorna = urlencode({**fragan, "per_page": "100"})
    sidorna = json.loads(_kor("gh", "api", "--paginate", "--slurp", f"{adressen}?{fragorna}"))
    return [posten for sidan in sidorna for posten in sidan[nyckeln]]


def _senaste_korningarna(grenen: str) -> dict[str, str]:
    """Id för den senaste körningen för varje commit i PR:ens gren, oavsett hur den gick."""
    korningarna = _fran_api(
        f"workflows/{ARBETSFLODET}/runs", "workflow_runs", event="pull_request", branch=grenen
    )
    i_ordning = sorted(
        korningarna, key=lambda korningen: (korningen["created_at"], korningen["id"])
    )
    return {korningen["head_sha"]: str(korningen["id"]) for korningen in i_ordning}


def _ar_gron(korningen: str) -> bool:
    """Jobbet blev grönt, och steget kördes och blev grönt. Ett överhoppat steg räknas inte."""
    jobben = _fran_api(f"runs/{korningen}/jobs", "jobs")
    utfallen = [
        (jobbet["conclusion"], steget["conclusion"])
        for jobbet in jobben
        if jobbet["name"] == JOBBET
        for steget in jobbet["steps"]
        if steget["name"] == STEGET
    ]
    return utfallen == [("success", "success")]


def _senaste_grona(commits: list[str], grenen: str) -> Gron:
    try:
        korningarna = _senaste_korningarna(grenen)
        for sha in commits:
            if sha in korningarna and _ar_gron(korningarna[sha]):
                return Gron(sha, korningarna[sha])
    except (KeyError, TypeError, ValueError) as fel:
        raise HelaKontrollen("svaret från GitHub gick inte att läsa") from fel
    raise HelaKontrollen(
        f"ingen tidigare commit i PR:en, efter en eventuell merge-commit, har {STEGET} grön"
    )


# --- Beslutet -------------------------------------------------------------------------


def _krav_pa_check_dok() -> None:
    try:
        makefilen = Path("Makefile").read_text(encoding="utf-8")
    except (OSError, ValueError) as fel:
        raise HelaKontrollen("det finns ingen Makefile som går att läsa") from fel
    if not MALET_CHECK_DOK.search(makefilen):
        raise HelaKontrollen("Makefile saknar målet check-dok")


def _krav_pa_bara_dokument(filerna: list[str], gron: Gron) -> None:
    if not filerna:
        raise HelaKontrollen(f"inget har ändrats sedan den gröna commiten {gron.sha}")
    andra = [filen for filen in filerna if not _ar_dokument(filen)]
    if andra:
        filen = SKRIVS_INTE_UT.sub("?", andra[0])
        raise HelaKontrollen(
            f"annat än dokument har ändrats sedan den gröna commiten {gron.sha}, till exempel "
            f"{filen}"
        )


def _gron_med_bara_dokument_efter() -> Gron:
    """Den gröna commiten som resultatet bygger på, eller HelaKontrollen med skälet."""
    if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
        raise HelaKontrollen("körningen gäller inte en PR")
    _krav_pa_check_dok()
    bas, head = _commiten_i("BAS_SHA"), _commiten_i("HEAD_SHA")
    gron = _senaste_grona(_tidigare_commits(bas, head), os.environ.get("HEAD_GREN", ""))
    _krav_pa_bara_dokument(_andrade_filer(gron.sha, head), gron)
    return gron


def _besluta() -> tuple[dict[str, str], str]:
    """Utdata och texten till sammanfattningen."""
    try:
        gron = _gron_med_bara_dokument_efter()
    except HelaKontrollen as skalet:
        return {"dokument": "nej", "gron": "", "korning": ""}, f"Hela kontrollen körs: {skalet}."
    texten = (
        f"Bara dokument har ändrats sedan commiten {gron.sha}, där {STEGET} var grön i körningen "
        f"{gron.korning}. Därför körs make check-dok i stället."
    )
    return {"dokument": "ja", "gron": gron.sha, "korning": gron.korning}, texten


def _lagg_till(variabeln: str, texten: str) -> None:
    """Skriver sist i filen som Actions pekar ut. Utanför Actions finns ingen fil."""
    if filen := os.environ.get(variabeln):
        with open(filen, "a", encoding="utf-8", errors="replace") as oppen:
            oppen.write(f"{texten}\n")


def main() -> int:
    utdata, texten = _besluta()
    print(texten)
    _lagg_till("GITHUB_STEP_SUMMARY", texten)
    _lagg_till("GITHUB_OUTPUT", "\n".join(f"{namn}={varde}" for namn, varde in utdata.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
