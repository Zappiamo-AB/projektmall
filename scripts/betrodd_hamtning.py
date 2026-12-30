"""Hämtar issues och PR:er från GitHub för `scripts/betrodd_text.py` (beslut R9 punkt 2).

Allt går via `gh api` mot REST, eftersom GraphQL är stängt i en autonom session
(docs/autonomt.md). `gh` byter själv ut `{owner}` och `{repo}` mot repot i arbetskatalogen.
Svaren är ofiltrerade. Det är `betrodd_text.py` som utelämnar text.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

REPOT = "repos/{owner}/{repo}"
SAKNAS = "(HTTP 404)"  # så slutar felet från `gh api` när ändpunkten inte finns

Svar = dict[str, Any]


class Hamtningsfel(Exception):
    """`gh` svarade med ett fel, eller med något som inte går att läsa."""


@dataclass(frozen=True)
class Issuen:
    issue: Svar
    kommentarer: list[Svar]
    overordnat: Svar | None
    sub_issues: list[Svar]


@dataclass(frozen=True)
class Pren:
    pr: Svar
    commits: list[Svar]
    kommentarer: list[Svar]
    granskningar: list[Svar]
    radkommentarer: list[Svar]


def gh_json(*argument: str) -> Any:
    try:
        korningen = subprocess.run(
            ("gh", *argument), check=True, capture_output=True, encoding="utf-8"
        )
        return json.loads(korningen.stdout)
    except subprocess.CalledProcessError as fel:
        raise Hamtningsfel(f"gh {' '.join(argument)}: {fel.stderr.strip()}") from fel
    except (OSError, ValueError) as fel:
        raise Hamtningsfel(f"gh {' '.join(argument)}: {fel}") from fel


def samtidigt(*hamtningarna: Callable[[], Any]) -> list[Any]:
    """Svaren i samma ordning som hämtningarna. Ett fel i någon av dem blir hela svaret, och
    den första i ordningen går före."""
    with ThreadPoolExecutor(max_workers=len(hamtningarna)) as tradarna:
        pagaende = [tradarna.submit(hamtningen) for hamtningen in hamtningarna]
        return [hamtningen.result() for hamtningen in pagaende]


def _objektet(andpunkt: str) -> Svar:
    svaret: Svar = gh_json("api", f"{REPOT}/{andpunkt}")
    return svaret


def _alla(andpunkt: str) -> list[Svar]:
    """Posterna från alla sidor."""
    sidorna = gh_json("api", "--paginate", "--slurp", f"{REPOT}/{andpunkt}?per_page=100")
    return [post for sidan in sidorna for post in sidan]


def _overordnat(nummer: int) -> Svar | None:
    """GitHub svarar 404 när issuen inte har något överordnat kort."""
    try:
        return _objektet(f"issues/{nummer}/parent")
    except Hamtningsfel as fel:
        if str(fel).endswith(SAKNAS):
            return None
        raise


def _issuen_sjalv(nummer: int) -> Svar:
    """GitHub svarar på `issues/<n>` också för en PR."""
    issuen = _objektet(f"issues/{nummer}")
    if "pull_request" in issuen:
        raise Hamtningsfel(
            f"#{nummer} är en PR. Kör `python3 scripts/betrodd_text.py pr {nummer}`."
        )
    return issuen


def hamta_issue(nummer: int) -> Issuen:
    return Issuen(
        *samtidigt(
            lambda: _issuen_sjalv(nummer),
            lambda: _alla(f"issues/{nummer}/comments"),
            lambda: _overordnat(nummer),
            lambda: _alla(f"issues/{nummer}/sub_issues"),
        )
    )


def hamta_pr(nummer: int) -> Pren:
    return Pren(
        *samtidigt(
            lambda: _objektet(f"pulls/{nummer}"),
            lambda: _alla(f"pulls/{nummer}/commits"),
            lambda: _alla(f"issues/{nummer}/comments"),
            lambda: _alla(f"pulls/{nummer}/reviews"),
            lambda: _alla(f"pulls/{nummer}/comments"),
        )
    )


def hamta_oppna() -> list[Svar]:
    """Öppna issues och PR:er. Ändpunkten ger båda, och bara de öppna när inget annat sägs."""
    return _alla("issues")


def hamta_repots_namn() -> str:
    """`<ägare>/<repo>`, som GitHub skriver det."""
    return str(gh_json("api", REPOT)["full_name"])
