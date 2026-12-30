"""Delar ett skalkommando åt hooken för betrodd text (beslut R9 punkt 4).

Delningen är avsiktligt grov och läser inte kommandot som skalet gör. `enkla_kommandon` delar
ett enkelt kommando i ord. Har kommandot något som kan gömma ett annat kommando (`$(…)`,
backtick, parenteser, en heredoc, en kommentar, `$'…'`, `eval` eller ett skal) ger den `None`.
Då letar anroparen i stället upp programmen direkt i texten och läser orden efter dem med
`orden_efter`. Ett citattecken som inte stängs ger `ValueError`.

Varje tecken läses ett fast antal gånger, så tiden växer linjärt med kommandots längd. Modulen
använder bara standardbiblioteket.
"""

from __future__ import annotations

import re

# Delarna i ett kommando. Den första som passar gäller, så ordningen spelar roll.
DELAR = re.compile(
    r"""
      (?P<fortsattning> \\\n )
    | (?P<mellanrum>    [ \t\r]+ )
    | (?P<kommentar>    (?<![^ \t\r\n;&|]) \# )
    | (?P<citat>        '[^']*' | "[^"\\]*(?:\\.[^"\\]*)*" )
    | (?P<oppning>      \$\( | \$(?=') | `(?=\w) )
    | (?P<gomt>         [`()] | << | [<>]\( )
    | (?P<omdirigering> \d*(?:&?>[>&|]?|<&?) )
    | (?P<slut>         [;&|\n]+ )
    | (?P<skyddat>      \\. )
    | (?P<text>         \$ | [^ \t\r\n'"\\`$()<>;&|]+ )
    | (?P<olasligt>     . )
    """,
    re.VERBOSE | re.DOTALL,
)
# Delarna som gör att kommandot inte är enkelt.
GOMMER = frozenset({"kommentar", "oppning", "gomt"})
# Delarna som avslutar orden efter ett program när kommandot inte är enkelt.
AVSLUTAR = GOMMER | {"slut", "olasligt"}
SKYDDAT_TECKEN = re.compile(r"\\(.)", re.DOTALL)
SUBSTITUTION = re.compile(r"\$\(|`")
# Program som kör text som kommandon, också text inom citattecken eller från ett rör.
SKAL = frozenset({"eval", "bash", "sh", "zsh", "dash", "ksh", "fish", "watch"})


def programnamn(ordet: str) -> str:
    """Namnet utan katalogen, som `gh` i `/usr/bin/gh`."""
    return ordet.rsplit("/", 1)[-1]


class Ordsamlare:
    """Sätter ihop delarna till ord och orden till kommandon, utan omdirigeringarnas mål."""

    def __init__(self) -> None:
        self.kommandon: list[list[str]] = [[]]
        self._ordet: list[str] = []
        self._ar_mal = False

    def lagg_till(self, sort: str, text: str) -> None:
        if sort in ("text", "citat", "skyddat"):
            self._ordet.append(text)
        elif sort != "fortsattning":
            self._avsluta_ordet()
        if sort == "omdirigering":
            self._ar_mal = True
        elif sort == "slut":
            self._ar_mal = False
            self.kommandon.append([])

    def _avsluta_ordet(self) -> None:
        if not self._ordet:
            return
        if not self._ar_mal:
            self.kommandon[-1].append("".join(self._ordet))
        self._ordet, self._ar_mal = [], False

    def klart(self) -> list[list[str]]:
        self._avsluta_ordet()
        return [kommando for kommando in self.kommandon if kommando]


def utan_citattecken(sort: str, text: str) -> str:
    """Delens text som den blir i ordet."""
    if sort == "skyddat":
        return text[1:]
    if sort != "citat":
        return text
    return text[1:-1] if text[0] == "'" else SKYDDAT_TECKEN.sub(r"\1", text[1:-1])


def gommer_nagot(sort: str, text: str) -> bool:
    """Sant om delen kan innehålla ett annat kommando, också `$(…)` inom dubbla citattecken."""
    if sort == "citat" and text[0] == '"':
        return SUBSTITUTION.search(SKYDDAT_TECKEN.sub("", text)) is not None
    return sort in GOMMER


def enkla_kommandon(text: str) -> list[list[str]] | None:
    """Orden i varje led i kedjan, eller None när kommandot inte är enkelt."""
    samlaren = Ordsamlare()
    enkelt = True
    for traff in DELAR.finditer(text):
        sort, delen = str(traff.lastgroup), traff.group()
        if sort == "olasligt":
            raise ValueError(f"{delen} stängs inte")
        enkelt = enkelt and not gommer_nagot(sort, delen)
        samlaren.lagg_till(sort, utan_citattecken(sort, delen))
    kommandona = samlaren.klart()
    kor_text = any(programnamn(ordet) in SKAL for orden in kommandona for ordet in orden)
    return kommandona if enkelt and not kor_text else None


def orden_efter(text: str, borjan: int, slut: int) -> list[str]:
    """Orden från `borjan` till det som avslutar kommandot, men högst till `slut`.

    Ett ord som fortsätter med en substitution får ett `$` sist, så att det syns att det inte
    går att läsa.
    """
    samlaren = Ordsamlare()
    for traff in DELAR.finditer(text, borjan, slut):
        sort, delen = str(traff.lastgroup), traff.group()
        if sort == "oppning":
            samlaren.lagg_till("text", "$")
        if sort in AVSLUTAR:
            break
        samlaren.lagg_till(sort, utan_citattecken(sort, delen))
    # Citattecken i kanten hör till texten runt kommandot, som i `bash -c "gh api \"…\""`.
    return [ordet.strip("\"'") for orden in samlaren.klart() for ordet in orden]
