"""Nekar andra vägar till andras text på GitHub än skriptet för betrodd text (beslut R9).

Vem som helst kan skriva en issue eller kommentar i ett publikt repo. Agenterna läser därför
sådan text med `scripts/betrodd_text.py`, som utelämnar det som andra än de betrodda har
skrivit. `skal_att_neka` prövar ett anrop från Claude Code och ger skälet att neka det, eller
`None` när det tillåts. Den läser varken disk eller nät.

Det här nekas:

- `gh issue` och `gh pr` med `view`, `list` och `status`, om inte `--json` väljer bara fält i
  `FALT_UTAN_TEXT`. Ett fält som inte står där räknas som text.
- `gh run list` på samma sätt, eftersom en körnings titel är PR:ens. `gh run view` nekas bara när
  `--json` väljer ett annat fält.
- `gh status`, `gh search`, `gh discussion`, `gh project item-list` och `gh project item-view`.
- `gh api` mot en ändpunkt med andras text. En skrivning dit tillåts med `--silent` eller
  `--jq`, eftersom GitHub annars svarar med hela objektet. GraphQL nekas alltid.
- `WebFetch`, `curl` och `wget` mot samma sidor och ändpunkter.

Ett enkelt kommando prövas ord för ord, och `gh` inom citattecken är då bara text. Kan
kommandot gömma ett annat kommando (`scripts/betrodd_kommando.py`) tillåts det bara om varje
`gh` i texten följs av en form i `KANDA_FORMER` eller en läsning utan text. Det som inte går att
läsa nekas, till exempel ett öppet citattecken eller en ändpunkt med en variabel. Falska träffar
är priset. Ett kommando utan `gh`, `curl` och `wget` prövas inte.

Hooken är ett skyddsräcke mot misstag, inte en gräns. De kända resterna står i R9 punkt 6.
Skriptet använder bara standardbiblioteket, så att hooken kan köras utan `uv`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import unquote

from betrodd_kommando import enkla_kommandon, orden_efter, programnamn

# --- Skälen som agenten får se ---

FALSK_TRAFF = (
    "Är det bara text som nämner kommandot: skriv texten i en fil och använd --body-file "
    "eller git commit -F."
)
LASNING = (
    "Det här kan visa text från andra än de betrodda avsändarna (beslut R9). Läs i stället med "
    "python3 scripts/betrodd_text.py issue <n>, pr <n> eller lista, och boardens kort med "
    "kort <n> eller status <n>. Körningar läses med gh run list --json "
    f"databaseId,status,conclusion. {FALSK_TRAFF}"
)
SKRIVNING = (
    "GitHub svarar på skrivningen med hela objektet, också text från andra än de betrodda "
    "avsändarna (beslut R9). Lägg till --silent, eller --jq med bara fältet du behöver, till "
    "exempel --jq .number. Flaggan ska stå före en $(…), eftersom hooken inte läser orden efter "
    f"den. Text läses in ur en fil med -F body=@<fil>. {FALSK_TRAFF}"
)
OLASLIGT = (
    "Hooken för betrodd text kan inte läsa kommandot (beslut R9). Stäng alla citattecken, skriv "
    "ut underkommandot, fälten och adressen utan variabler, och kör gh som ett eget kommando. "
    "Issues och PR:er läses med python3 scripts/betrodd_text.py issue <n> eller pr <n>. "
    f"{FALSK_TRAFF}"
)

# --- Programmen och formerna ---

# Programmen som prövas, som egna ord i texten. `gh.txt` och `--grep=high` är inte `gh`.
PROGRAM = re.compile(r"(?<![\w.$-])(gh|curl|wget)(?![\w.,:/=+@-])")
PROGRAMNAMN = frozenset({"gh", "curl", "wget"})
# Tecken som skalet byter ut mot något annat. `{owner}` i en ändpunkt byter gh själv ut.
BYTS_UT = re.compile(r"[$`*\[]|\{[^{}]*,")

# Kommandon som alltid visar andras text, vad som än står efter dem.
GRUPPER_MED_BARA_TEXT = frozenset({"discussion", "search", "status"})
# Underkommandona där `--json` avgör om svaret har andras text.
LASANDE_UNDERKOMMANDON = {
    "issue": frozenset({"view", "list", "ls", "status"}),
    "pr": frozenset({"view", "list", "ls", "status"}),
    "run": frozenset({"view", "list", "ls"}),
}
# Tillåts också utan `--json`, för att agenterna ska kunna läsa varför CI fallerar.
EN_KORNING = ("run", "view")
KORT_PA_BOARDEN = frozenset({"item-list", "item-view"})
# Det som får stå efter `gh` i ett kommando som inte är enkelt, utöver `api` och läsningar utan
# text. None betyder att alla underkommandon tillåts.
KANDA_FORMER: dict[str, frozenset[str] | None] = {
    "issue": frozenset({"close", "comment", "create", "delete", "edit", "reopen"}),
    "pr": frozenset(
        {"checkout", "checks", "close", "comment", "create", "diff", "edit", "merge"}
        | {"ready", "reopen", "review", "update-branch"}
    ),
    "auth": None,
    "label": None,
    "project": None,
    "release": None,
    "repo": None,
    "run": None,
    "workflow": None,
}
# Fälten i `--json` som inte är fritext från avsändaren: först för issues och PR:er, sedan för
# körningar.
FALT_UTAN_TEXT = frozenset(
    """
    additions assignees author baseRefName baseRefOid changedFiles closed closedAt createdAt
    deletions files fullDatabaseId headRefName headRefOid headRepository headRepositoryOwner id
    isCrossRepository isDraft isPinned labels maintainerCanModify mergeCommit mergeStateStatus
    mergeable mergedAt mergedBy milestone number reviewDecision reviewRequests state stateReason
    statusCheckRollup updatedAt url

    attempt conclusion databaseId event headBranch headSha jobs startedAt status
    workflowDatabaseId workflowName
    """.split()
)

# --- Flaggorna till gh api ---

LANGA_NAMN = {
    "-X": "--method",
    "-f": "--raw-field",
    "-F": "--field",
    "-H": "--header",
    "-q": "--jq",
    "-t": "--template",
    "-p": "--preview",
}
API_FLAGGOR_MED_VARDE = frozenset(LANGA_NAMN.values()) | {"--input", "--hostname", "--cache"}
API_FLAGGOR_SOM_SKICKAR = frozenset({"--raw-field", "--field", "--input"})
API_FLAGGOR_SOM_TYSTAR = frozenset({"--silent", "--jq"})

# --- Adresserna ---

GITHUB = re.compile(r"(?<![\w.-])(www\.|api\.)?github\.com(?::\d+)?(/[^\s'\"]*)?", re.IGNORECASE)
API_DELAR_MED_TEXT = frozenset(
    {"issues", "pulls", "comments", "reviews", "events", "timeline"}
    | {"discussions", "notifications", "search", "graphql"}
)
# Korten på en projektboard, men inte boardens fält.
BOARDENS_KORT = frozenset({"projectsv2", "items"})
# Själva körningarna, som har PR:ens titel. Jobben under en körning och en omkörning har den inte.
KORNINGAR = re.compile(
    r"actions/(?:runs(?:/[^/]+(?:/attempts/[^/]+)?)?|workflows/[^/]+/runs)", re.IGNORECASE
)
SIDOR_MED_TEXT = frozenset({"issues", "pulls", "notifications", "search"})
# Delen efter `/<ägare>/<repo>/`, och efter `/orgs/<organisation>/`.
REPOSIDOR_MED_TEXT = frozenset({"discussions", "issues", "pull", "pulls", "projects"})
# En adress där värden, eller hela adressen, är en variabel.
VARIABEL_SOM_ADRESS = re.compile(r"\$|https?://[^/]*\$")


def ar_olasligt(ordet: str) -> bool:
    return BYTS_UT.search(ordet) is not None


# --- Adresser och ändpunkter ---


def adressens_delar(adressen: str) -> list[str]:
    """Delarna mellan snedstrecken, utan frågan och fragmentet."""
    vagen = re.split(r"[?#]", adressen, maxsplit=1)[0]
    return [delen for delen in unquote(vagen).lower().split("/") if delen]


def andpunkten_har_text(andpunkt: str) -> bool:
    """Sant om API:ets ändpunkt kan svara med andras text. Repots namn räknas inte."""
    delarna = adressens_delar(andpunkt)
    if delarna[:1] == ["repos"]:
        delarna = delarna[3:]
    if BOARDENS_KORT.issubset(delarna) or KORNINGAR.fullmatch("/".join(delarna)):
        return True
    return not API_DELAR_MED_TEXT.isdisjoint(delarna)


def sidan_har_text(vagen: str) -> bool:
    """Sant om sidan på github.com kan visa andras text, som `/o/r/issues/5`."""
    delarna = adressens_delar(vagen)
    return not (
        SIDOR_MED_TEXT.isdisjoint(delarna[:1]) and REPOSIDOR_MED_TEXT.isdisjoint(delarna[2:3])
    )


def adressen_har_text(adressen: str) -> bool:
    for vard, vagen in GITHUB.findall(adressen):
        har_text = andpunkten_har_text if vard.lower() == "api." else sidan_har_text
        if har_text(vagen):
            return True
    return False


def har_olaslig_adress(ordet: str) -> bool:
    if VARIABEL_SOM_ADRESS.match(ordet):
        return True
    return GITHUB.search(ordet) is not None and ar_olasligt(ordet)


def skal_for_hamtning(ord_: list[str]) -> str | None:
    """`curl` och `wget` får hämta det som inte är en sida eller ändpunkt med andras text."""
    if any(adressen_har_text(ordet) for ordet in ord_):
        return LASNING
    if any(har_olaslig_adress(ordet) for ordet in ord_):
        return OLASLIGT
    return None


# --- gh api ---


def las_flaggan(ordet: str) -> tuple[str, str]:
    """Flaggans långa namn och värdet som sitter ihop med den, som i `-XPOST` och `--jq=.id`."""
    if ordet.startswith("--"):
        namnet, _, vardet = ordet.partition("=")
        return namnet, vardet
    return LANGA_NAMN.get(ordet[:2], ordet[:2]), ordet[2:].removeprefix("=")


def las_api_anropet(ord_: list[str]) -> tuple[list[str], dict[str, str]]:
    """Orden som kan vara ändpunkten, och flaggorna med sina värden."""
    andpunkter: list[str] = []
    flaggorna: dict[str, str] = {}
    resten = iter(ord_)
    for ordet in resten:
        if not ordet.startswith("-"):
            andpunkter.append(ordet)
            continue
        namnet, vardet = las_flaggan(ordet)
        if not vardet and namnet in API_FLAGGOR_MED_VARDE:
            vardet = next(resten, "")
        flaggorna[namnet] = vardet
    return andpunkter, flaggorna


def ar_skrivning(flaggorna: dict[str, str]) -> bool:
    """`gh api` skriver med en annan metod än GET, och med fält när ingen metod står."""
    if "--method" in flaggorna:
        return flaggorna["--method"].upper() != "GET"
    return not API_FLAGGOR_SOM_SKICKAR.isdisjoint(flaggorna)


def skal_for_andpunkt_med_text(andpunkter: list[str], flaggorna: dict[str, str]) -> str | None:
    """Bara en skrivning med tyst svar tillåts, och aldrig GraphQL."""
    ar_graphql = any("graphql" in adressens_delar(ordet) for ordet in andpunkter)
    if ar_graphql or not ar_skrivning(flaggorna):
        return LASNING
    return SKRIVNING if API_FLAGGOR_SOM_TYSTAR.isdisjoint(flaggorna) else None


def skal_for_api(ord_: list[str], strikt: bool) -> str | None:
    andpunkter, flaggorna = las_api_anropet(ord_)
    if strikt and not andpunkter:
        return OLASLIGT
    if any(ar_olasligt(ordet) for ordet in (*andpunkter, flaggorna.get("--method", ""))):
        return OLASLIGT
    med_text = [ordet for ordet in andpunkter if andpunkten_har_text(ordet)]
    return skal_for_andpunkt_med_text(med_text, flaggorna) if med_text else None


# --- Övriga gh ---


def nasta_ord(ord_: list[str]) -> tuple[str, list[str]]:
    """Det första ordet som inte är en flagga eller dess värde, och orden efter det.

    Som gh själv räknar den med att en flagga utan `=` före underkommandot tar nästa ord som
    värde, som `-R o/r`.
    """
    plats = 0
    while plats < len(ord_) and ord_[plats].startswith("-"):
        flaggan = ord_[plats]
        tar_nasta = "=" not in flaggan and (flaggan.startswith("--") or len(flaggan) == 2)
        plats += 2 if tar_nasta else 1
    return (ord_[plats], ord_[plats + 1 :]) if plats < len(ord_) else ("", [])


def valda_falt(ord_: list[str]) -> list[str]:
    """Alla fält som `--json` väljer, i båda skrivsätten."""
    varden = [ordet.partition("=")[2] for ordet in ord_ if ordet.startswith("--json=")]
    varden += [
        vardet for flaggan, vardet in zip(ord_, ord_[1:], strict=False) if flaggan == "--json"
    ]
    return [faltet for vardet in varden for faltet in vardet.split(",")]


def visar_kommentarer(gruppen: str, ord_: list[str]) -> bool:
    """Sant om `--comments` eller `-c` står i kommandot. I `gh run list` är `-c` en commit."""
    return gruppen != "run" and any(ordet.startswith(("--comments", "-c")) for ordet in ord_)


def skal_for_lasning(formen: tuple[str, str], ord_: list[str]) -> str | None:
    """`view`, `list` och `status` tillåts bara med fält utan text, och utan `--comments`."""
    falten = valda_falt(ord_)
    if any(ar_olasligt(faltet) for faltet in falten):
        return OLASLIGT
    utan_text = FALT_UTAN_TEXT.issuperset(falten) if falten else formen == EN_KORNING
    return None if utan_text and not visar_kommentarer(formen[0], ord_) else LASNING


def ar_kand_form(gruppen: str, underkommandot: str) -> bool:
    if gruppen not in KANDA_FORMER:
        return False
    tillatna = KANDA_FORMER[gruppen]
    return tillatna is None or underkommandot in tillatna


def visar_alltid_text(gruppen: str, underkommandot: str) -> bool:
    return gruppen in GRUPPER_MED_BARA_TEXT or (
        gruppen == "project" and underkommandot in KORT_PA_BOARDEN
    )


def ar_lasning(gruppen: str, underkommandot: str) -> bool:
    return underkommandot in LASANDE_UNDERKOMMANDON.get(gruppen, ())


def skal_for_gh(ord_: list[str], strikt: bool) -> str | None:
    """Prövar orden efter `gh`. Med `strikt` nekas också det som inte är en känd form."""
    gruppen, resten = nasta_ord(ord_)
    if gruppen == "api":
        return skal_for_api(resten, strikt)
    formen = (gruppen, nasta_ord(resten)[0])
    if any(map(ar_olasligt, formen)):
        return OLASLIGT
    if visar_alltid_text(*formen):
        return LASNING
    if ar_lasning(*formen):
        return skal_for_lasning(formen, ord_)
    return OLASLIGT if strikt and not ar_kand_form(*formen) else None


# --- Hela kommandot ---


def skal_for_programmet(programmet: str, ord_: list[str], strikt: bool) -> str | None:
    return skal_for_gh(ord_, strikt) if programmet == "gh" else skal_for_hamtning(ord_)


def skal_for_enkelt(ord_: list[str]) -> str | None:
    """Prövar det första programmet i ledet, också efter ett omslag som `env` eller `do`."""
    for plats, ordet in enumerate(ord_):
        if programnamn(ordet) in PROGRAMNAMN:
            return skal_for_programmet(programnamn(ordet), ord_[plats + 1 :], strikt=False)
    return None


def skal_for_sammansatt(text: str) -> str | None:
    """Prövar varje program i texten, också inom citattecken, med orden fram till nästa."""
    traffarna = list(PROGRAM.finditer(text))
    granserna = [traff.start() for traff in traffarna[1:]] + [len(text)]
    skalen = (
        skal_for_programmet(traff[1], orden_efter(text, traff.end(), grans), strikt=True)
        for traff, grans in zip(traffarna, granserna, strict=True)
    )
    return next((skalet for skalet in skalen if skalet), None)


def skal_for_bash(kommando: str) -> str | None:
    if not PROGRAM.search(kommando):
        return None
    try:
        leden = enkla_kommandon(kommando)
    except ValueError:
        return OLASLIGT
    if leden is None:
        return skal_for_sammansatt(kommando)
    return next((skalet for skalet in map(skal_for_enkelt, leden) if skalet), None)


def skal_for_webfetch(adressen: str) -> str | None:
    return LASNING if adressen_har_text(adressen) else None


# Verktygen som prövas, med fältet som prövas och funktionen som gör det.
VERKTYG = {"Bash": ("command", skal_for_bash), "WebFetch": ("url", skal_for_webfetch)}


def skal_att_neka(anrop: Mapping[str, Any]) -> str | None:
    """Skälet att neka anropet, eller None när det tillåts."""
    verktyget = anrop.get("tool_name")
    if not isinstance(verktyget, str):
        return OLASLIGT
    if verktyget not in VERKTYG:
        return None
    faltet, prova = VERKTYG[verktyget]
    indata = anrop.get("tool_input")
    vardet = indata.get(faltet) if isinstance(indata, Mapping) else None
    return prova(vardet) if isinstance(vardet, str) else OLASLIGT
