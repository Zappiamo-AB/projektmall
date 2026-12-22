"""Python-adaptern för arkitekturgrinden: beroendena mellan kontexterna (beslut R8).

Kontexterna är underkatalogerna i katalogen som `--kontexter` anger, till exempel
`src/exempel`, där `exempel` är paketet. Adaptern läser varje `.py`-fil i kontexterna med
`ast` och räknar en import till en annan kontext som ett beroende: absoluta importer
(`import exempel.mejl`, `from exempel import mejl`) och relativa (`from ..mejl import x`).
Importer under `if TYPE_CHECKING:` räknas inte, eftersom de inte körs. Bara standardbiblioteket
behövs. Resultatet skrivs som JSON på stdout, i formatet som `scripts/arkitekturmatt.py` läser:

    {"beroenden": {"bokning": ["gemensamt"], "gemensamt": [], "mejl": ["bokning"]}}

    python3 scripts/adaptrar/python_beroenden.py --kontexter src/exempel [--rot KATALOG]
"""

# Grindarna ska gå att köra med macOS `/usr/bin/python3`, som är Python 3.9.
from __future__ import annotations

import argparse
import ast
import json
import sys
from collections.abc import Iterator
from pathlib import Path


def _ar_type_checking(villkor: ast.expr) -> bool:
    """Om villkoret är `TYPE_CHECKING` eller `typing.TYPE_CHECKING`."""
    if isinstance(villkor, ast.Name):
        return villkor.id == "TYPE_CHECKING"
    return isinstance(villkor, ast.Attribute) and villkor.attr == "TYPE_CHECKING"


def _barnens_importer(barn: ast.AST) -> Iterator[ast.AST]:
    """Importerna i en nod. Under `if TYPE_CHECKING:` räknas bara grenen `else`."""
    if isinstance(barn, (ast.Import, ast.ImportFrom)):
        return iter([barn])
    if isinstance(barn, ast.If) and _ar_type_checking(barn.test):
        return importerna(ast.Module(body=barn.orelse, type_ignores=[]))
    return importerna(barn)


def importerna(nod: ast.AST) -> Iterator[ast.AST]:
    """Import-noderna i koden, utan dem under `if TYPE_CHECKING:`."""
    for barn in ast.iter_child_nodes(nod):
        yield from _barnens_importer(barn)


def _paketet_for(modul: list[str], ar_init: bool) -> list[str]:
    """Paketet som en relativ import utgår från: modulen själv för `__init__.py`."""
    return modul if ar_init else modul[:-1]


def _basen(nod: ast.ImportFrom, modul: list[str], ar_init: bool) -> list[str]:
    """Modulen som `from ... import` hämtar från, som delar av ett absolut namn."""
    if nod.level == 0:
        return (nod.module or "").split(".")
    paketet = _paketet_for(modul, ar_init)
    upp = paketet[: len(paketet) - (nod.level - 1)]
    return upp + (nod.module.split(".") if nod.module else [])


def importerade_namn(nod: ast.AST, modul: list[str], ar_init: bool) -> list[list[str]]:
    """De absoluta namnen som importen hämtar, som delar."""
    if isinstance(nod, ast.ImportFrom):
        basen = _basen(nod, modul, ar_init)
        return [[*basen, alias.name] for alias in nod.names]
    if isinstance(nod, ast.Import):
        return [alias.name.split(".") for alias in nod.names]
    return []


def _kontexten(namn: list[str], paket: str, kontexter: set[str]) -> str | None:
    """Kontexten som namnet ligger i, när det börjar med paketet och en känd kontext."""
    i_paketet = namn[:1] == [paket]
    kontext = namn[1] if len(namn) > 1 else None
    return kontext if i_paketet and kontext in kontexter else None


def filens_beroenden(fil: Path, kallrot: Path, paket: str, kontexter: set[str]) -> set[str]:
    """Kontexterna som filen importerar."""
    relativ = fil.relative_to(kallrot).with_suffix("")
    modul = list(relativ.parts)
    ar_init = modul[-1] == "__init__"
    if ar_init:
        modul = modul[:-1]
    trad = ast.parse(fil.read_text(encoding="utf-8"), filename=str(fil))
    return {
        kontext
        for nod in importerna(trad)
        for namn in importerade_namn(nod, modul, ar_init)
        if (kontext := _kontexten(namn, paket, kontexter)) is not None
    }


def _ar_kontext(katalog: Path) -> bool:
    """Om katalogen är en kontext: ett paketnamn, men inte `__pycache__`."""
    namn = katalog.name
    return katalog.is_dir() and namn.isidentifier() and not namn.startswith("__")


def beroendena(katalog: Path) -> dict[str, list[str]]:
    """Per kontext under katalogen: de andra kontexterna som den importerar, sorterade."""
    kontexter = {barn.name for barn in katalog.iterdir() if _ar_kontext(barn)}
    resultat = {}
    for kontext in sorted(kontexter):
        filerna = sorted((katalog / kontext).rglob("*.py"))
        anvanda = set().union(
            *(filens_beroenden(fil, katalog.parent, katalog.name, kontexter) for fil in filerna)
        )
        resultat[kontext] = sorted(anvanda - {kontext})
    return resultat


def main() -> None:
    tolk = argparse.ArgumentParser(description="Beroendena mellan kontexterna i ett paket.")
    tolk.add_argument("--rot", type=Path, default=Path.cwd(), help="projektets rot")
    tolk.add_argument("--kontexter", required=True, help="katalogen med kontexterna")
    args = tolk.parse_args()
    katalog = args.rot / args.kontexter
    if not katalog.is_dir():
        raise SystemExit(f"Katalogen {args.kontexter} med kontexterna finns inte i {args.rot}.")
    json.dump({"beroenden": beroendena(katalog)}, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
