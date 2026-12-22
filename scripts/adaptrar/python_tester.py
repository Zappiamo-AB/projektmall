"""Python-adaptern för kravmatrisen: testerna med märkningar och bevis (beslut R8).

Adaptern samlar in testerna under `<rot>/tests` med pytests insamling i samma process, en per
testfunktion också när den är parametriserad. Den läser märkningarna
`@pytest.mark.scenario("<spec>", "<id>")` och anropen `bevis(page, "<id>")` i testfunktionens
kod. Ett bevis vars id inte är en sträng i koden räknas som `bevis_utan_strang`. Nivån är
katalogen närmast under `tests/`, eller `tests` för en fil direkt där. En fil som inte går att
samla in hindrar inte de andra, men står under `fel`. Resultatet skrivs som JSON på stdout, i
formatet som `scripts/kravmatris_data.py` läser. Kräver pytest i projektets miljö.

    uv run python scripts/adaptrar/python_tester.py [--rot KATALOG]
"""

# Grindarna ska gå att köra med macOS `/usr/bin/python3`, som är Python 3.9.
from __future__ import annotations

import argparse
import ast
import contextlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

BEVIS = "bevis"


def _ar_bevis(anropet: ast.Call) -> bool:
    funktionen = anropet.func
    namn = funktionen.id if isinstance(funktionen, ast.Name) else getattr(funktionen, "attr", "")
    return namn == BEVIS and len(anropet.args) >= 2


def anropen_till_bevis(fil: Path, funktionen: str) -> list[ast.Call]:
    """Anropen `bevis(page, id)` i testfunktionens kod."""
    trad = ast.parse(fil.read_text(encoding="utf-8"))
    return [
        nod
        for definition in ast.walk(trad)
        if isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef))
        and definition.name == funktionen
        for nod in ast.walk(definition)
        if isinstance(nod, ast.Call) and _ar_bevis(nod)
    ]


def _bevis_id(anropet: ast.Call) -> str | None:
    """Id:t när det är en sträng i koden, annars None."""
    argumentet = anropet.args[1]
    if isinstance(argumentet, ast.Constant) and isinstance(argumentet.value, str):
        return argumentet.value
    return None


def testet(rot: Path, test: pytest.Item) -> dict[str, Any]:
    """Ett test i formatet som kravmatrisen läser."""
    namn = getattr(test, "originalname", test.name)
    delar = test.path.relative_to(rot / "tests").parts
    bevis_id = [_bevis_id(anropet) for anropet in anropen_till_bevis(test.path, namn)]
    markningar = sorted({(str(m.args[0]), str(m.args[1])) for m in test.iter_markers("scenario")})
    return {
        "id": test.nodeid.split("[")[0],
        "niva": delar[0] if len(delar) > 1 else "tests",
        "namn": namn,
        "markningar": [list(markning) for markning in markningar],
        "bevis": sorted(i for i in bevis_id if i is not None),
        "bevis_utan_strang": None in bevis_id,
    }


class Insamlingen:
    """Pytest-pluginen: sparar testerna och filerna som inte gick att samla in."""

    def __init__(self) -> None:
        self.testerna: list[pytest.Item] = []
        self.fel: list[str] = []

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        if report.failed:
            self.fel.append(report.nodeid)

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        self.testerna = list(session.items)


def samla_testerna(rot: Path) -> dict[str, Any]:
    """Testerna under `<rot>/tests`, sorterade efter id, och filerna som inte gick att läsa."""
    insamlingen = Insamlingen()
    argumenten = [str(rot / "tests"), "--collect-only", "-q", "--rootdir", str(rot)]
    argumenten += ["--continue-on-collection-errors", "-p", "no:cacheprovider"]
    with contextlib.redirect_stdout(sys.stderr):
        pytest.main(argumenten, plugins=[insamlingen])
    testerna = {t["id"]: t for t in (testet(rot, test) for test in insamlingen.testerna)}
    return {"tester": [testerna[i] for i in sorted(testerna)], "fel": sorted(insamlingen.fel)}


def main() -> None:
    tolk = argparse.ArgumentParser(description="Testerna med märkningar och bevis, som JSON.")
    tolk.add_argument("--rot", type=Path, default=Path.cwd(), help="projektets rot")
    args = tolk.parse_args()
    data = samla_testerna(args.rot.resolve())
    json.dump(data, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
