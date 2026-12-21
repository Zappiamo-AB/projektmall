"""Boardens ägare och nummer läses från miljön, så att varje projekt anger sin egen board.

Arbetsflödet `bocka-av.yml` sätter `PROJEKT_NUMMER` från repo-variabeln med samma namn.
Ägaren är `PROJEKT_AGARE`, och annars organisationen som äger repot
(`GITHUB_REPOSITORY_OWNER`, som GitHub sätter i varje jobb).
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import uppgifter as skript


def test_boardens_adress_fran_variablerna() -> None:
    miljo = {"PROJEKT_AGARE": "Zappiamo-AB", "PROJEKT_NUMMER": "3"}
    assert skript.boardens_adress(miljo) == ("Zappiamo-AB", 3)


def test_agaren_ar_repots_organisation_om_den_inte_anges() -> None:
    miljo = {"GITHUB_REPOSITORY_OWNER": "Zappiamo-AB", "PROJEKT_NUMMER": "2"}
    assert skript.boardens_adress(miljo) == ("Zappiamo-AB", 2)


@pytest.mark.parametrize(
    "miljo",
    [
        {"GITHUB_REPOSITORY_OWNER": "Zappiamo-AB"},
        {"GITHUB_REPOSITORY_OWNER": "Zappiamo-AB", "PROJEKT_NUMMER": ""},
        {"GITHUB_REPOSITORY_OWNER": "Zappiamo-AB", "PROJEKT_NUMMER": "ett"},
    ],
)
def test_en_board_som_inte_ar_angiven_ger_ett_tydligt_fel(miljo: dict[str, str]) -> None:
    with pytest.raises(skript.BoardenSaknas, match="PROJEKT_NUMMER"):
        skript.boardens_adress(miljo)


def test_en_agare_som_saknas_ger_ett_fel_om_agaren() -> None:
    with pytest.raises(skript.BoardenSaknas, match="PROJEKT_AGARE"):
        skript.boardens_adress({"PROJEKT_NUMMER": "1"})
