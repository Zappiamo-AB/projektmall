"""Id:t och statusen för en issues kort på projektboarden (beslut R9 punkt 2).

Svaret från `gh project item-list` har också titlar och texter. Härifrån kommer bara kortets id
och fältet Status, så att ingen annans text följer med. Boardens ägare och nummer står i
`config/betrodda.toml`.
"""

from __future__ import annotations

from typing import Any

import betrodd_hamtning
from betrodda_avsandare import Betrodda

GRANSEN = "10000"  # fler kort än boarden har, eftersom `gh` annars bara hämtar 30

Kort = dict[str, Any]


class Boardfel(Exception):
    """Boarden är inte ifylld, eller så har issuen inget kort där."""


def _hamta_korten(betrodda: Betrodda) -> list[Kort]:
    svaret = betrodd_hamtning.gh_json(
        "project",
        "item-list",
        str(betrodda.boardens_nummer),
        "--owner",
        betrodda.boardens_agare,
        "--limit",
        GRANSEN,
        "--format",
        "json",
    )
    korten: list[Kort] = svaret["items"]
    return korten


def _ar_issuens(kortet: Kort, issuen: tuple[str, int, str]) -> bool:
    innehallet = kortet.get("content") or {}
    return tuple(innehallet.get(falt) for falt in ("type", "number", "repository")) == issuen


def _issuens_kort(nummer: int, betrodda: Betrodda) -> Kort:
    if not (betrodda.boardens_agare and betrodda.boardens_nummer):
        raise Boardfel("Fyll i agare och nummer under [boarden] i config/betrodda.toml.")
    korten, repot = betrodd_hamtning.samtidigt(
        lambda: _hamta_korten(betrodda), betrodd_hamtning.hamta_repots_namn
    )
    for kortet in korten:
        if _ar_issuens(kortet, ("Issue", nummer, repot)):
            return kortet
    raise Boardfel(f"Issue #{nummer} har inget kort på projektboarden.")


def kortets_id(nummer: int, betrodda: Betrodda) -> str:
    return str(_issuens_kort(nummer, betrodda)["id"])


def kortets_status(nummer: int, betrodda: Betrodda) -> str:
    """`gh` utelämnar nyckeln `status` när kortet inte har någon status."""
    kortet = _issuens_kort(nummer, betrodda)
    return f"{kortet['id']} Status: {kortet.get('status') or 'saknas'}"
