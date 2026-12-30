"""Granskarens använda och nekade kommandon, till körningens logg (beslut R9 punkt 7).

Agentgranskningen i CI kör skriptet med filen som claude-code-action lämnar som
`execution_file`, en JSON-lista med meddelanden:

    python3 -E -s main-skript/scripts/granskarens_kommandon.py <fil>

Skriptet skriver en rad per anrop, `använt: …` eller `nekat: …`, och sist antalen. Verktygens
svar, granskarens meddelanden och prompten skrivs aldrig ut, och nycklar maskeras. Text som
granskaren skriver på kommandots första rad, till exempel efter `--body`, syns som en del av
kommandot. Loggen är publik, så ett fel ger svarskoden 1 och ett meddelande utan filens innehåll.

Skriptet använder bara standardbiblioteket.
"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FEL = 1
LANGST = 200
MASKEN = "[MASKERAD]"
ANVANT = "använt"
NEKAT = "nekat"

# Fälten som får visas. För andra verktyg visas bara namnet.
FALTEN = {
    "Bash": ("command",),
    "Read": ("file_path",),
    "Grep": ("pattern", "path"),
    "Glob": ("pattern", "path"),
}

NYCKLARNA = re.compile(
    r"gh[pousr]_[\w.-]{16,}"  # GitHub. Punkterna finns i ghs_<appens id>_<JWT>.
    r"|github_pat_\w+"
    r"|sk-ant-[\w-]+"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}"
    r"|xox[a-z]-[\w-]+"
    r"|eyJ[\w-]+(?:\.[\w-]*){2,}",  # JWT
    re.ASCII,
)
# Styrtecknen, och Unicodes tecken för ny rad och nytt stycke.
STYRTECKNEN = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")


class Filfel(Exception):
    """Filen går inte att läsa. Meddelandet har inget av filens innehåll."""


@dataclass(frozen=True)
class Anrop:
    """Ett verktygsanrop. `raden` är verktyget och uppgiften, klara att visa."""

    id: str
    raden: str


# --- Filen ----------------------------------------------------------------------------


def _las(filen: Path) -> list[Any]:
    try:
        meddelandena = json.loads(filen.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as fel:
        # Bara felets typ, eftersom felets text kan citera filen.
        raise Filfel(f"filen gick inte att läsa ({type(fel).__name__})") from None
    if not isinstance(meddelandena, list):
        raise Filfel("filen är inte en JSON-lista")
    return meddelandena


def _objekt(varde: object) -> dict[str, Any]:
    """Värdet, eller ett tomt objekt när filen har något annat där."""
    return varde if isinstance(varde, dict) else {}


def _lista(varde: object) -> list[Any]:
    return varde if isinstance(varde, list) else []


def _text(varde: object) -> str:
    return varde if isinstance(varde, str) else ""


# --- Raden för ett anrop --------------------------------------------------------------


def _stadad(texten: str) -> str:
    """Maskeras före avkortningen, eftersom en avkortad nyckel inte går att känna igen."""
    texten = STYRTECKNEN.sub(" ", NYCKLARNA.sub(MASKEN, texten))
    return texten if len(texten) <= LANGST else texten[: LANGST - 1] + "…"


def _uppgiften(verktyget: str, indata: dict[str, Any]) -> str:
    varden = [_text(indata.get(faltet)) for faltet in FALTEN.get(verktyget, ())]
    uppgiften = " ".join(vardet for vardet in varden if vardet)
    if verktyget == "Bash":
        # Tomma rader först hoppas över, så att kommandot syns.
        uppgiften = uppgiften.lstrip().split("\n", 1)[0]
    return _stadad(uppgiften)


def _anropet(id_: object, verktyget: object, indata: object) -> Anrop:
    namnet = _text(verktyget)
    raden = f"{_stadad(namnet) or 'okänt verktyg'} {_uppgiften(namnet, _objekt(indata))}"
    return Anrop(_text(id_), raden.rstrip())


# --- Anropen i filen ------------------------------------------------------------------


def _delarna(meddelandena: list[Any]) -> Iterator[dict[str, Any]]:
    """Delarna i granskarens egna meddelanden."""
    for meddelandet in map(_objekt, meddelandena):
        if meddelandet.get("type") == "assistant":
            yield from map(_objekt, _lista(_objekt(meddelandet.get("message")).get("content")))


def _gjorda(meddelandena: list[Any]) -> list[Anrop]:
    return [
        _anropet(delen.get("id"), delen.get("name"), delen.get("input"))
        for delen in _delarna(meddelandena)
        if delen.get("type") == "tool_use"
    ]


def _nekade(meddelandena: list[Any]) -> list[Anrop] | None:
    """Anropen i slutmeddelandets `permission_denials`, eller None när listan saknas."""
    for meddelandet in map(_objekt, reversed(meddelandena)):
        nekandena = meddelandet.get("permission_denials")
        if meddelandet.get("type") == "result" and isinstance(nekandena, list):
            return [
                _anropet(nekat.get("tool_use_id"), nekat.get("tool_name"), nekat.get("tool_input"))
                for nekat in map(_objekt, nekandena)
            ]
    return None


def _med_utfall(gjorda: list[Anrop], nekade: list[Anrop]) -> list[tuple[str, Anrop]]:
    """Anropen i den ordning de gjordes, och sist de som bara står bland de nekade."""
    nekade_id = {anropet.id for anropet in nekade if anropet.id}
    gjorda_id = {anropet.id for anropet in gjorda if anropet.id}
    utfallen = [(NEKAT if anropet.id in nekade_id else ANVANT, anropet) for anropet in gjorda]
    return utfallen + [(NEKAT, anropet) for anropet in nekade if anropet.id not in gjorda_id]


def raderna(meddelandena: list[Any]) -> list[str]:
    """En rad per anrop, och sist antalen."""
    nekade = _nekade(meddelandena)
    utfallen = _med_utfall(_gjorda(meddelandena), nekade or [])
    antalen = Counter(utfallet for utfallet, _ in utfallen)
    antal_nekade = "okänt, slutmeddelandet saknas" if nekade is None else antalen[NEKAT]
    return [
        *(f"{utfallet}: {anropet.raden}" for utfallet, anropet in utfallen),
        f"Använda: {antalen[ANVANT]}. Nekade: {antal_nekade}.",
    ]


# --- Kommandot ------------------------------------------------------------------------


def main(argv: list[str]) -> int:
    tolken = argparse.ArgumentParser(description="Granskarens använda och nekade kommandon.")
    tolken.add_argument("fil", type=Path)
    try:
        rader = raderna(_las(tolken.parse_args(argv).fil))
    except Filfel as fel:
        print(f"granskarens_kommandon: {fel}", file=sys.stderr)
        return FEL
    # Runnern utför inga kommandon i loggen mellan markörerna.
    markoren = secrets.token_hex(16)
    texten = "\n".join([f"::stop-commands::{markoren}", *rader, f"::{markoren}::", ""])
    # En ensam surrogat i filen går inte att koda och blir ett frågetecken.
    sys.stdout.buffer.write(texten.encode("utf-8", errors="replace"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
