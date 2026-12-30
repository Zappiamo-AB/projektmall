"""Vem som är betrodd, enligt `config/betrodda.toml` (beslut R9 punkt 1).

En avsändare är inloggningsnamnet hos GitHub, eller `None` för en borttagen användare, som
aldrig är betrodd. Listan läses bredvid skriptet, alltså från samma utcheckning.
"""

# Skripten och hookarna kräver lägst Pythonversionen i .python-version (beslut R1).
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LISTAN = Path(__file__).resolve().parents[1] / "config" / "betrodda.toml"
UTELAMNAD = "*Texten är utelämnad: den är från en avsändare som inte är betrodd ({avsandaren}).*"
BORTTAGEN = "en borttagen användare"


class Listfel(Exception):
    """Listan saknas, är inte TOML eller har ett felaktigt fält."""


@dataclass(frozen=True)
class Betrodda:
    """`avsandare` är betrodda för all text, och `med_markor` bara för ett inlägg som börjar
    med en av `markorer`. `verktygsbotar` är inte betrodda, men deras inlägg hindrar inte
    agentgranskningen i CI."""

    avsandare: tuple[str, ...]
    med_markor: tuple[str, ...]
    markorer: tuple[str, ...]
    verktygsbotar: tuple[str, ...] = ()
    boardens_agare: str = ""
    boardens_nummer: int = 0

    def ar_forfattare(self, avsandaren: str | None) -> bool:
        """För titlar, texter och commit-meddelanden, där ingen markör gäller."""
        return avsandaren in self.avsandare

    def ar_inlagg(self, avsandaren: str | None, texten: str) -> bool:
        """För kommentarer, granskningar och radkommentarer."""
        if self.ar_forfattare(avsandaren):
            return True
        return avsandaren in self.med_markor and texten.startswith(self.markorer)

    def ar_kand_bot(self, avsandaren: str | None) -> bool:
        """En bot vars inlägg kan utelämnas utan att agentgranskningen i CI hoppas över."""
        return avsandaren in self.med_markor or avsandaren in self.verktygsbotar


def namnet(avsandaren: str | None) -> str:
    return BORTTAGEN if avsandaren is None else avsandaren


def utelamnad(avsandaren: str | None) -> str:
    """Raden som står i stället för en text som inte är betrodd."""
    return UTELAMNAD.format(avsandaren=namnet(avsandaren))


def _ar_text(varde: object) -> bool:
    return isinstance(varde, str) and varde != ""


def _texterna(listan: dict[str, Any], falt: str) -> tuple[str, ...]:
    """En tom text godtas inte, eftersom varje kommentar börjar med en tom markör."""
    varde = listan.get(falt)
    if not isinstance(varde, list) or not all(_ar_text(text) for text in varde):
        raise Listfel(f"{falt} i {LISTAN.name} ska vara en lista med texter som inte är tomma")
    return tuple(varde)


def _verktygsbotarna(listan: dict[str, Any]) -> tuple[str, ...]:
    """Fältet får saknas, och då finns inga verktygsbotar."""
    return _texterna(listan, "verktygsbotar") if "verktygsbotar" in listan else ()


def _las_toml(fil: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(fil.read_text(encoding="utf-8"))
    except (OSError, ValueError) as fel:
        raise Listfel(f"{fil} går inte att läsa: {fel}") from fel


def las(fil: Path = LISTAN) -> Betrodda:
    listan = _las_toml(fil)
    boarden = listan.get("boarden", {})
    if not isinstance(boarden, dict):
        raise Listfel(f"boarden i {LISTAN.name} ska vara en tabell")
    return Betrodda(
        avsandare=_texterna(listan, "avsandare"),
        med_markor=_texterna(listan, "med_markor"),
        markorer=_texterna(listan, "markorer"),
        verktygsbotar=_verktygsbotarna(listan),
        boardens_agare=boarden.get("agare", ""),
        boardens_nummer=boarden.get("nummer", 0),
    )
