"""Projektets inställningar för sandlådan, i `agent/projekt.json` (docs/autonomt.md).

Allt i sandlådan som skiljer ett projekt från ett annat står i filen:

- `namn`: kort namn med små bokstäver, siffror och bindestreck. Ger agentens kataloger, till
  exempel `~/.local/share/<namn>-agent`, och nonos profil.
- `repo`: `organisation/repo` på GitHub.
- `app`: GitHub-appen som sessionerna arbetar som: `namn`, `app_id`, `installation_id` och
  `anvandar_id` (botens användar-id, för commitadressen). Id:na är inte hemliga.
- `skyddat`: projektets egna `filer` och `kataloger` som en session inte får skriva, utöver
  dem som alltid är skyddade (`scripts/agentskydd.py`), till exempel `go.mod` eller `infra`.
- `natverk.vardar`: värdarna för språkets paket, utöver GitHub och Anthropic.
- `nono`: nonos basprofil (`bas`) och grupper (`grupper`) för språkets verktyg.

Filen ligger i `agent/`, som en session inte får skriva i, och skripten läser den från klonen
av `main`. Skalskript får ett fält med:

    python3 scripts/agentprojekt.py falt namn
    python3 scripts/agentprojekt.py gitanvandare

Den fasta tolken (`fasta_tolken`) är Homebrews Python i versionen i `.python-version` i repots
rot, den enda källan för versionen (beslut R1 punkt 4).

Skriptet använder bara standardbiblioteket.
"""

# Starten kör skriptet med Homebrews Python i versionen i .python-version (beslut R1).
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

STANDARDFIL = Path(__file__).resolve().parents[1] / "agent" / "projekt.json"
NAMN = re.compile(r"[a-z0-9][a-z0-9-]*")
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
STANDARDBAS = "python-dev"
SKALETS_FALT = ("namn", "repo", "repo_namn", "app_namn")
# Den fasta tolken är sökvägen följd av versionen i filen (beslut R1 punkt 4). Formatet är
# strikt, `3.NN` eller `3.NN.N` med bara ASCII-siffror, så att filen inte kan peka tolken någon
# annanstans. Sökvägen använder bara `3.NN`. agent/start.sh och agent/i_sandladan.sh godtar samma
# innehåll.
VERSIONSFIL = Path(__file__).resolve().parents[1] / ".python-version"
HOMEBREWS_PYTHON = "/opt/homebrew/bin/python"
VERSIONSFORMAT = re.compile(r"(3\.[0-9]{2})(\.[0-9]+)?\n?")


class Projektfel(Exception):
    """Inställningen saknas, är inte JSON eller har ett felaktigt fält."""


@dataclass(frozen=True)
class Projekt:
    namn: str
    repo: str
    app_namn: str = ""
    app_id: str = ""
    installation_id: str = ""
    anvandar_id: str = ""
    skyddade_filer: tuple[str, ...] = ()
    skyddade_kataloger: tuple[str, ...] = ()
    vardar: tuple[str, ...] = ()
    nono_bas: str = STANDARDBAS
    nono_grupper: tuple[str, ...] = ()

    @property
    def repo_namn(self) -> str:
        return self.repo.split("/")[1]


def _objekt(varde: object, falt: str) -> dict[str, object]:
    if not isinstance(varde, dict):
        raise Projektfel(f"{falt} ska vara ett objekt")
    return varde


def _text(objekt: dict[str, object], falt: str, standard: str = "") -> str:
    varde = objekt.get(falt, standard)
    if not isinstance(varde, str):
        raise Projektfel(f"{falt} ska vara en text")
    return varde


def _lista(objekt: dict[str, object], falt: str) -> tuple[str, ...]:
    varde = objekt.get(falt, [])
    if not isinstance(varde, list) or not all(isinstance(del_, str) for del_ in varde):
        raise Projektfel(f"{falt} ska vara en lista med texter")
    return tuple(varde)


def _kontrollerad(varde: str, monster: re.Pattern[str], falt: str, exempel: str) -> str:
    if not monster.fullmatch(varde):
        raise Projektfel(f"{falt} ska se ut som {exempel}, inte {varde!r}")
    return varde


def _las_json(fil: Path) -> dict[str, object]:
    try:
        innehall = json.loads(fil.read_text(encoding="utf-8"))
    except (OSError, ValueError) as fel:
        raise Projektfel(f"{fil} går inte att läsa: {fel}") from fel
    if not isinstance(innehall, dict):
        raise Projektfel(f"{fil} ska vara ett objekt")
    return innehall


def las(fil: Path) -> Projekt:
    """Läser och kontrollerar inställningen. Bara `namn` och `repo` krävs."""
    innehall = _las_json(fil)
    app = _objekt(innehall.get("app", {}), "app")
    skyddat = _objekt(innehall.get("skyddat", {}), "skyddat")
    natverk = _objekt(innehall.get("natverk", {}), "natverk")
    nono = _objekt(innehall.get("nono", {}), "nono")
    return Projekt(
        namn=_kontrollerad(_text(innehall, "namn"), NAMN, "namn", "musiksorterare"),
        repo=_kontrollerad(_text(innehall, "repo"), REPO, "repo", "Zappiamo-AB/musiksorterare"),
        app_namn=_text(app, "namn"),
        app_id=_text(app, "app_id"),
        installation_id=_text(app, "installation_id"),
        anvandar_id=_text(app, "anvandar_id"),
        skyddade_filer=_lista(skyddat, "filer"),
        skyddade_kataloger=_lista(skyddat, "kataloger"),
        vardar=_lista(natverk, "vardar"),
        nono_bas=_text(nono, "bas", STANDARDBAS),
        nono_grupper=_lista(nono, "grupper"),
    )


def fasta_tolken(fil: Path = VERSIONSFIL) -> str:
    """Den fasta tolken för versionen i `.python-version`. Saknas filen eller har den ett
    annat format än `3.NN` eller `3.NN.N` är det ett `Projektfel`. Sökvägen använder bara
    `3.NN`."""
    try:
        # Byte och inte text, så att `\r` inte blir radslut. Skalskripten godtar inte heller `\r`.
        innehall = fil.read_bytes().decode("utf-8")
    except (OSError, ValueError) as fel:
        raise Projektfel(f"{fil.name} går inte att läsa: {fel}") from fel
    version = VERSIONSFORMAT.fullmatch(innehall)
    if not version:
        raise Projektfel(
            f"{fil.name} ska innehålla en version som 3.NN eller 3.NN.N, inte {innehall!r}"
        )
    return HOMEBREWS_PYTHON + version.group(1)


def las_fasta_tolken(fil: Path = VERSIONSFIL) -> tuple[str, str]:
    """Den fasta tolken och en tom text, eller en tom tolk och skälet att den saknas. För
    hooken, som nekar allt i stället för att krascha (`scripts/agentskydd.py`)."""
    try:
        return fasta_tolken(fil), ""
    except Projektfel as fel:
        return "", str(fel)


def gitanvandare(projekt: Projekt) -> str:
    """Git-identiteten för sessionens commits: appens bot, så att det syns vem som skrev dem."""
    if not projekt.app_namn or not projekt.anvandar_id:
        raise Projektfel("app.namn och app.anvandar_id behövs för sessionens git-identitet")
    bot = f"{projekt.app_namn}[bot]"
    adress = f"{projekt.anvandar_id}+{bot}@users.noreply.github.com"
    return f"[user]\n\tname = {bot}\n\temail = {adress}\n"


def _svar(argument: argparse.Namespace) -> str:
    projekt = las(Path(argument.fil))
    if argument.kommando == "gitanvandare":
        return gitanvandare(projekt)
    if argument.falt not in SKALETS_FALT:
        raise Projektfel(f"okänt fält {argument.falt}, välj bland {', '.join(SKALETS_FALT)}")
    return f"{getattr(projekt, argument.falt)}\n"


def main(argument: list[str]) -> int:
    tolk = argparse.ArgumentParser(description="Projektets inställningar för sandlådan.")
    tolk.add_argument("--fil", default=str(STANDARDFIL))
    kommandon = tolk.add_subparsers(dest="kommando", required=True)
    kommandon.add_parser("falt").add_argument("falt")
    kommandon.add_parser("gitanvandare")
    try:
        sys.stdout.write(_svar(tolk.parse_args(argument)))
    except Projektfel as fel:
        print(f"agentprojekt: {fel}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
