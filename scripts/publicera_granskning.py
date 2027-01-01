"""Publicerar agentgranskningen på PR:en (beslut R9 punkt 7).

Jobbet `publicera` i agentgranskningen kör skriptet från `main`, med granskarens svar i
miljövariabeln `GRANSKNING`:

    python3 -E -s main-skript/scripts/publicera_granskning.py <pr> <commit-sha>

Svaret är ett JSON-objekt med `sammanfattning` och `radkommentarer`, där varje post har `fil`,
`rad` och `text`. Hela svaret prövas innan något skickas. Radkommentarerna skickas först, en i
taget. De som GitHub avvisar läggs sist i sammanfattningen, som skickas sist. Nycklar maskeras i
all text.

Svarskoden är 1 när svaret inte går att publicera eller sammanfattningen inte går att skicka.
Loggen är publik, så meddelandena citerar varken svaret eller det `gh` skriver.

Skriptet använder bara standardbiblioteket och `scripts/granskarens_kommandon.py`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Any

from granskarens_kommandon import MASKEN, NYCKLARNA

FEL = 1
LANGST = 65_536  # GitHubs gräns för en kommentar
AVKORTAD = "\n\n*Texten är avkortad.*"
MARKOREN = "## Agentgranskning"  # står i config/betrodda.toml
RUBRIKEN = f"{MARKOREN} av "
UTAN_RAD = "### Radkommentarer utan rad i diffen"
STATUSEN = re.compile(r"HTTP \d{3}")


class Svarsfel(Exception):
    """Svaret går inte att publicera. Meddelandet citerar det inte."""


class Skickfel(Exception):
    """`gh` kunde inte skicka. Meddelandet har bara GitHubs statuskod."""


@dataclass(frozen=True)
class Radkommentar:
    fil: str
    rad: int
    text: str


@dataclass(frozen=True)
class Granskning:
    sammanfattning: str
    radkommentarer: list[Radkommentar]


@dataclass(frozen=True)
class Malet:
    """PR:en och commiten som granskningen gäller."""

    pr: int
    commit: str


# --- Svaret ---------------------------------------------------------------------------


def _faltet(objektet: object, namnet: str, typen: type) -> Any:
    """Fältets värde. Typen ska vara exakt, eftersom `True` annars räknas som ett heltal."""
    if not isinstance(objektet, dict) or type(objektet.get(namnet)) is not typen:
        raise Svarsfel(f"fältet {namnet} saknas eller har fel typ")
    return objektet[namnet]


def _stadad(texten: str) -> str:
    """Texten med nycklarna maskerade. En ensam surrogat går inte att skicka och blir `?`."""
    gar_att_skicka = texten.encode("utf-8", errors="replace").decode("utf-8")
    return NYCKLARNA.sub(MASKEN, gar_att_skicka)


def _radkommentaren(posten: object) -> Radkommentar:
    rad = _faltet(posten, "rad", int)
    if rad < 1:
        raise Svarsfel("fältet rad är mindre än 1")
    return Radkommentar(
        fil=_stadad(_faltet(posten, "fil", str)),
        rad=rad,
        text=_stadad(_faltet(posten, "text", str)),
    )


def tolka(svaret: str) -> Granskning:
    """Granskningen i svaret, med nycklarna maskerade."""
    try:
        objektet = json.loads(svaret)
    except (ValueError, RecursionError) as fel:
        # Bara felets typ, eftersom felets text kan citera svaret.
        raise Svarsfel(f"svaret är inte JSON ({type(fel).__name__})") from None
    sammanfattningen = _stadad(_faltet(objektet, "sammanfattning", str)).strip()
    if not sammanfattningen:
        raise Svarsfel("sammanfattningen är tom")
    posterna = _faltet(objektet, "radkommentarer", list)
    return Granskning(sammanfattningen, [_radkommentaren(posten) for posten in posterna])


# --- Texterna -------------------------------------------------------------------------


def _avkortad(texten: str) -> str:
    return texten if len(texten) <= LANGST else texten[: LANGST - len(AVKORTAD)] + AVKORTAD


def _med_markoren(texten: str) -> str:
    """Radkommentarens text, med markören som första rad."""
    forsta_raden = texten.partition("\n")[0].rstrip()
    return texten if forsta_raden == MARKOREN else f"{MARKOREN}\n\n{texten}"


def _med_rubriken(texten: str, commiten: str) -> str:
    return texten if texten.startswith(RUBRIKEN) else f"{RUBRIKEN}{commiten[:7]}\n\n{texten}"


def _kommentarens_text(sammanfattningen: str, commiten: str, avvisade: list[Radkommentar]) -> str:
    """Sammanfattningen, och sist radkommentarerna som GitHub avvisade."""
    delarna = [_med_rubriken(sammanfattningen, commiten)]
    if avvisade:
        delarna.append(UTAN_RAD)
    delarna += [f"`{avvisad.fil}:{avvisad.rad}`\n\n{avvisad.text}" for avvisad in avvisade]
    return _avkortad("\n\n".join(delarna))


# --- GitHub ---------------------------------------------------------------------------


def _gh(*argument: str, indata: str) -> None:
    try:
        subprocess.run(
            ("gh", *argument), input=indata, check=True, capture_output=True, encoding="utf-8"
        )
    except subprocess.CalledProcessError as fel:
        statusen = STATUSEN.search(fel.stderr)
        raise Skickfel(statusen[0] if statusen else f"gh gav svarskod {fel.returncode}") from None
    except OSError as fel:
        raise Skickfel(f"gh gick inte att köra ({type(fel).__name__})") from None


def _skicka_radkommentaren(malet: Malet, kommentaren: Radkommentar) -> None:
    """På den nya sidan av diffen. `gh` byter själv ut `{owner}` och `{repo}`."""
    falten = {
        "body": _avkortad(_med_markoren(kommentaren.text)),
        "commit_id": malet.commit,
        "path": kommentaren.fil,
        "line": kommentaren.rad,
        "side": "RIGHT",
    }
    andpunkten = f"repos/{{owner}}/{{repo}}/pulls/{malet.pr}/comments"
    flaggorna = ("--method", "POST", "--silent", "--input", "-")
    _gh("api", andpunkten, *flaggorna, indata=json.dumps(falten))


def _skicka_radkommentarerna(
    malet: Malet, radkommentarerna: list[Radkommentar]
) -> list[Radkommentar]:
    """Skickar dem i ordning och lämnar de som inte gick att skicka."""
    avvisade = []
    for nummer, kommentaren in enumerate(radkommentarerna, start=1):
        try:
            _skicka_radkommentaren(malet, kommentaren)
        except Skickfel as fel:
            print(f"Radkommentar {nummer} läggs i sammanfattningen: {fel}")
            avvisade.append(kommentaren)
    return avvisade


def publicera(granskningen: Granskning, malet: Malet) -> None:
    avvisade = _skicka_radkommentarerna(malet, granskningen.radkommentarer)
    texten = _kommentarens_text(granskningen.sammanfattning, malet.commit, avvisade)
    _gh("pr", "comment", str(malet.pr), "--body-file", "-", indata=texten)


# --- Kommandot ------------------------------------------------------------------------


def main(argv: list[str]) -> int:
    tolken = argparse.ArgumentParser(description="Publicerar agentgranskningen på PR:en.")
    tolken.add_argument("pr", type=int)
    tolken.add_argument("commit")
    argumenten = tolken.parse_args(argv)
    try:
        granskningen = tolka(os.environ.get("GRANSKNING", ""))
        publicera(granskningen, Malet(argumenten.pr, argumenten.commit))
    except Svarsfel as fel:
        print(f"publicera_granskning: {fel}. Inget publicerades.", file=sys.stderr)
        return FEL
    except Skickfel as fel:
        print(f"publicera_granskning: sammanfattningen skickades inte: {fel}", file=sys.stderr)
        return FEL
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
