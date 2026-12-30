"""Issues och PR:er med bara betrodd text (beslut R9).

Agenterna läser issues och PR:er med det här skriptet, inte med `gh` direkt. Text från en
avsändare som inte är betrodd enligt `config/betrodda.toml` ersätts med en rad som namnger
avsändaren:

    python3 scripts/betrodd_text.py issue 12    # med kommentarer, överordnat kort, sub-issues
    python3 scripts/betrodd_text.py pr 12       # med commits, kommentarer och granskningar
    python3 scripts/betrodd_text.py lista       # öppna issues och PR:er med nummer och titel
    python3 scripts/betrodd_text.py granskas 12 # om agentgranskningen i CI ska köras för PR:en
    python3 scripts/betrodd_text.py kort 12     # id:t för issuens kort på projektboarden
    python3 scripts/betrodd_text.py status 12   # kortets id och status
    python3 scripts/betrodd_text.py hook        # PreToolUse-hooken, anropet på standard in

Allt hämtas innan något skrivs ut, så ett fel från GitHub ger svarskoden 1 och ingen halv text.
`granskas` svarar 0 när granskningen ska köras och 3 när den ska hoppas över, med skälet på
standard ut. `hook` svarar 0 för att tillåta och 2 för att neka, med skälet på standard fel, och
nekar när anropet inte går att pröva.

Skriptet använder bara standardbiblioteket.
"""

# Skripten och hookarna kräver lägst Pythonversionen i .python-version (beslut R1).
from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from typing import Any

import betrodd_boarden
import betrodd_hamtning
import betrodda_avsandare
from betrodda_avsandare import Betrodda, namnet, utelamnad

TILLAT = 0
FEL = 1
NEKA = 2
HOPPAS_OVER = 3

Svar = dict[str, Any]


# --- Delarna av utskriften ----------------------------------------------------------


def _avsandaren(svaret: Svar) -> str | None:
    """Inloggningsnamnet. GitHub ger `null` för en borttagen användare."""
    return (svaret.get("user") or {}).get("login")


def _texten(svaret: Svar) -> str:
    return svaret.get("body") or ""


def _ar_utelamnat(inlagget: Svar, betrodda: Betrodda) -> bool:
    return not betrodda.ar_inlagg(_avsandaren(inlagget), _texten(inlagget))


def _har_text(inlagget: Svar) -> bool:
    return _texten(inlagget).strip() != ""


def _avsnittet(rubriken: str, raderna: list[str]) -> list[str]:
    return [f"## {rubriken}", "", *raderna, ""] if raderna else []


def _huvudet(slaget: str, svaret: Svar, betrodda: Betrodda) -> list[str]:
    avsandaren = _avsandaren(svaret)
    rubriken = f"# {slaget} #{svaret['number']}"
    texten = utelamnad(avsandaren)
    if betrodda.ar_forfattare(avsandaren):
        rubriken += f": {svaret['title']}"
        texten = _texten(svaret)
    return [rubriken, "", f"Från {namnet(avsandaren)}", "", texten, ""]


def _titelraden(svaret: Svar, betrodda: Betrodda) -> str:
    avsandaren = _avsandaren(svaret)
    titeln = svaret["title"] if betrodda.ar_forfattare(avsandaren) else utelamnad(avsandaren)
    slaget = "PR" if "pull_request" in svaret else "Issue"
    return f"- {slaget} #{svaret['number']}: {titeln}"


def _titelraderna(svaren: list[Svar], betrodda: Betrodda) -> list[str]:
    return [_titelraden(svaret, betrodda) for svaret in svaren]


def _inlagget(svaret: Svar, betrodda: Betrodda, platsen: str = "") -> list[str]:
    """`platsen` skrivs bara för betrodd text, eftersom den har ett filnamn ur PR:en."""
    avsandaren = _avsandaren(svaret)
    rubriken = f"### Från {namnet(avsandaren)}"
    if _ar_utelamnat(svaret, betrodda):
        return [rubriken, "", utelamnad(avsandaren), ""]
    return [f"{rubriken}{platsen}", "", _texten(svaret), ""]


def _kommentarerna(svaren: list[Svar], betrodda: Betrodda) -> list[str]:
    return [rad for svaret in svaren for rad in _inlagget(svaret, betrodda)]


def _granskningarna(svaren: list[Svar], betrodda: Betrodda) -> list[str]:
    """GitHub skapar en granskning utan text runt radkommentarer. Den visas inte."""
    med_text = [svaret for svaret in svaren if _har_text(svaret)]
    return [
        rad
        for svaret in med_text
        for rad in _inlagget(svaret, betrodda, f" ({svaret.get('state')})")
    ]


def _radkommentarerna(svaren: list[Svar], betrodda: Betrodda) -> list[str]:
    return [
        rad
        for svaret in svaren
        for rad in _inlagget(
            svaret, betrodda, f" om `{svaret.get('path')}`, rad {svaret.get('line')}"
        )
    ]


def _commitsen(pren: betrodd_hamtning.Pren, betrodda: Betrodda) -> list[str]:
    """Meddelandena räknas som PR-författarens, eftersom commitens författare går att förfalska."""
    avsandaren = _avsandaren(pren.pr)
    if not betrodda.ar_forfattare(avsandaren):
        return [utelamnad(avsandaren)]
    return [
        rad
        for commiten in pren.commits
        for rad in (f"### {commiten['sha'][:7]}", "", commiten["commit"]["message"], "")
    ]


# --- Om agentgranskningen i CI ska köras (beslut R9 punkt 7) ------------------------


def _hindrar_granskningen(inlagget: Svar, betrodda: Betrodda) -> bool:
    """Text som `pr` utelämnar hindrar granskningen, om den inte är från en känd bot."""
    return (
        _har_text(inlagget)
        and _ar_utelamnat(inlagget, betrodda)
        and not betrodda.ar_kand_bot(_avsandaren(inlagget))
    )


def _de_som_hindrar(pren: betrodd_hamtning.Pren, betrodda: Betrodda) -> list[str]:
    """Namnen, ett per avsändare. För PR:ens författare gäller varken markören eller
    `verktygsbotar`."""
    inlaggen = [*pren.kommentarer, *pren.granskningar, *pren.radkommentarer]
    hindren = [inlagget for inlagget in inlaggen if _hindrar_granskningen(inlagget, betrodda)]
    if not betrodda.ar_forfattare(_avsandaren(pren.pr)):
        hindren.insert(0, pren.pr)
    return list(dict.fromkeys(namnet(_avsandaren(hindret)) for hindret in hindren))


def granskas(nummer: int, betrodda: Betrodda) -> tuple[int, str]:
    """Svarskoden och en rad som förklarar den. Raden namnger avsändarna men citerar aldrig
    deras text."""
    namnen = _de_som_hindrar(betrodd_hamtning.hamta_pr(nummer), betrodda)
    if not namnen:
        return 0, "Agentgranskningen ska köras."
    return HOPPAS_OVER, f"PR:en har text från avsändare som inte är betrodda: {', '.join(namnen)}."


# --- Kommandona ---------------------------------------------------------------------


def issue_text(nummer: int, betrodda: Betrodda) -> str:
    issuen = betrodd_hamtning.hamta_issue(nummer)
    overordnat = [issuen.overordnat] if issuen.overordnat else []
    return "\n".join(
        [
            *_huvudet("Issue", issuen.issue, betrodda),
            *_avsnittet("Överordnat kort", _titelraderna(overordnat, betrodda)),
            *_avsnittet("Sub-issues", _titelraderna(issuen.sub_issues, betrodda)),
            *_avsnittet("Kommentarer", _kommentarerna(issuen.kommentarer, betrodda)),
        ]
    )


def pr_text(nummer: int, betrodda: Betrodda) -> str:
    pren = betrodd_hamtning.hamta_pr(nummer)
    return "\n".join(
        [
            *_huvudet("PR", pren.pr, betrodda),
            *_avsnittet("Commits", _commitsen(pren, betrodda)),
            *_avsnittet("Kommentarer", _kommentarerna(pren.kommentarer, betrodda)),
            *_avsnittet("Granskningar", _granskningarna(pren.granskningar, betrodda)),
            *_avsnittet("Radkommentarer", _radkommentarerna(pren.radkommentarer, betrodda)),
        ]
    )


def lista_text(betrodda: Betrodda) -> str:
    raderna = _titelraderna(betrodd_hamtning.hamta_oppna(), betrodda)
    return "\n".join(raderna) or "Inga öppna issues eller PR:er."


MED_NUMMER: dict[str, Callable[[int, Betrodda], str]] = {
    "issue": issue_text,
    "pr": pr_text,
    "kort": betrodd_boarden.kortets_id,
    "status": betrodd_boarden.kortets_status,
}


def _svaret(argumenten: argparse.Namespace) -> tuple[int, str]:
    """Svarskoden och texten."""
    betrodda = betrodda_avsandare.las()
    if argumenten.kommando == "lista":
        return 0, lista_text(betrodda)
    if argumenten.kommando == "granskas":
        return granskas(argumenten.nummer, betrodda)
    return 0, MED_NUMMER[argumenten.kommando](argumenten.nummer, betrodda)


def _las(argumenten: argparse.Namespace) -> int:
    try:
        koden, texten = _svaret(argumenten)
    except (
        betrodda_avsandare.Listfel,
        betrodd_hamtning.Hamtningsfel,
        betrodd_boarden.Boardfel,
    ) as fel:
        print(f"betrodd_text: {fel}", file=sys.stderr)
        return FEL
    print(texten.rstrip())
    return koden


# --- Hooken -------------------------------------------------------------------------


def _skal_att_neka() -> str | None:
    """Prövar anropet på standard in. Varje fel nekar, eftersom Claude Code släpper igenom
    anropet när hooken kraschar."""
    try:
        import betrodd_hook

        anropet = json.load(sys.stdin)
        if not isinstance(anropet, dict):
            return "Anropet till hooken är inte ett JSON-objekt, så det nekas."
        return betrodd_hook.skal_att_neka(anropet)
    except Exception as fel:
        return f"Anropet gick inte att pröva ({type(fel).__name__}: {fel}), så det nekas."


def _hook() -> int:
    skalet = _skal_att_neka()
    if skalet is None:
        return TILLAT
    print(skalet, file=sys.stderr)
    return NEKA


def main(argv: list[str]) -> int:
    tolken = argparse.ArgumentParser(description="Issues och PR:er med bara betrodd text.")
    kommandona = tolken.add_subparsers(dest="kommando", required=True)
    for namn in (*MED_NUMMER, "granskas"):
        kommandona.add_parser(namn).add_argument("nummer", type=int)
    kommandona.add_parser("lista")
    kommandona.add_parser("hook")
    argumenten = tolken.parse_args(argv)
    return _hook() if argumenten.kommando == "hook" else _las(argumenten)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
