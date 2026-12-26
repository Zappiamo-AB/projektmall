"""Håller subagenterna till sina områden (beslut R3).

Subagenterna `testskrivare`, `implementerare` och `efterarbetare` (`.claude/agents/`) har var
sitt område. Det här skriptet är en `PreToolUse`-hook i agentdefinitionerna. Rollen är första
argumentet, och Claude Code skickar anropet som JSON på standard in. Skriptet svarar 0 för att
tillåta och 2 för att neka, med skälet på standard fel.

- Repot är varje worktree som `git worktree list` visar från projektkatalogen
  (`CLAUDE_PROJECT_DIR`), inte bara projektkatalogen (beslut R3). Områdena
  räknas från roten i den worktree där filen ligger. Ligger en worktree inuti en annan, till
  exempel under `.claude/worktrees/`, räknas de från den inre. En sökväg utanför alla
  worktrees nekas. Går `git` inte att köra, eller är projektkatalogen inte en av worktreerna,
  är bara projektkatalogen repot. Rötterna ger `repots_rotter` i `scripts/subagentskydd.py`,
  som förgranskarens och utforskarens hook räknar repot med.
- Testfilerna är de som matchar mönstren under nyckeln `tester` i `.claude/omraden.json` i
  roten av filens worktree, till exempel `["**/*_test.go"]` i Go. Utan inställningen är de
  allt under `tests/`. Går inställningen inte att läsa nekas båda rollerna.
- `testskrivare` får bara skriva (`Edit`, `Write`) i testfilerna, och aldrig i de styrande
  dokumenten eller i `.git`.
- `implementerare` får skriva i repot, men inte i testfilerna, inte i de styrande
  dokumenten (`specs/`, `.specify/`, `.claude/` och `CLAUDE.md`) och inte i `.git`.
  I huvudklonen är `.git` en katalog, och i en länkad worktree är det en fil som pekar på
  huvudklonen. Båda är stängda. Bara ledet `.git` är stängt, så `.gitignore` och `.github/`
  är öppna.
- De två får köra CodeScenes `code_health_review`, eftersom de skriver filer.
  `efterarbetare` får det inte.
- Sökvägen jämförs utan hänsyn till stora och små bokstäver för båda, så `Tests/` matchar
  `tests/**`, `Regler_TEST.go` matchar `**/*_test.go` och `.GIT/` är stängt.
  `~`, `..` och symboliska länkar löses upp innan ledet räknas.
- Ingen av dem får köra `git commit`, `git push` eller `gh` i `Bash`, inte heller som en del
  av en kedja med `;`, `&&`, `||` eller `|`, eller på en egen rad. En radbrytning utanför
  citattecken skiljer kommandon. En radbrytning inom citattecken gör det inte. En kommentar
  med `#` döljer ingenting: radbrytningen efter den skiljer fortfarande kommandon, och ett
  nekat kommando efter `#` på samma rad nekas också.
- `efterarbetare` ändrar inga filer. Dess `Bash` har samma spärrlista som förgranskaren och
  utforskaren (beslut R3, `skal_att_neka_kommando` i `scripts/subagentskydd.py`):
  läsande kommandon tillåts med valfria flaggor, pipes, kedjor och citattecken, och
  kommandona på spärrlistan nekas när de står först i ett led eller i `$(…)` och backtick.
  Spärrlistan är exempel på det som ändrar repot, GitHub eller filer, inte allt. Den nekar
  till exempel `gh pr merge`, `gh pr close`, `gh issue close`, skrivande `git`, `rm` och
  omdirigering till en fil. Utöver de läsande `gh`-kommandona får efterarbetaren
  `gh issue create` (också med `--parent`), `gh project item-edit` och `gh issue edit`
  (`EFTERARBETARENS_GH_KOMMANDON`, beslut R3 punkt 6). `gh issue edit` får bara flaggorna
  `--title`, `--body`, `--parent`, `--add-sub-issue` och `--repo`, med kortformerna `-t`, `-b`
  och `-R`, med eller utan värde efter `=`. Övriga flaggor nekas, till exempel de som ändrar
  etiketter, ansvariga eller milstolpar, eller tar bort en förälder. Ett ord som börjar med
  `-` räknas som en flagga, så också ett värde som börjar med `-` nekas.
- `Read`, `Grep`, `Glob` och `SubagentHandback` (svaret till sessionen som startade
  subagenten) släpps igenom för alla tre. Efterarbetarens `Read` prövar inga sökvägar.

Känd begränsning: för `testskrivare` och `implementerare` nekas bara de namngivna kommandona.
`Bash` kan skriva filer på andra sätt, till exempel med omdirigering eller ett eget skript, och
det stoppar inte hooken. Sökvägsreglerna gäller alltså `Edit` och `Write`, inte `Bash`.
Efterarbetarens spärrlista går också att komma runt, till exempel med `| sh`. Det är
avsiktligt: hooken är ett skyddsräcke mot misstag, inte en gräns (beslut R3).
Spärrlistan har också de två resterna från en förgranskning i DJ Piggvar, som står i
`scripts/subagentskydd.py`: kommandon som ändrar något men inte står på listan tillåts (till
exempel `git rm` och `touch`), och ett kommando efter ett skalord eller ett omslagskommando
prövas inte (till exempel `… | xargs rm` och `env git push`). Hooken vet inte heller om en
annan session arbetar i en worktree. Det är en skriven regel för huvudagenten (beslut R3).
Hooken litar dessutom på `git worktree list`, och `git worktree add` är inte
spärrad, så en testskrivare eller implementerare kan lägga till en worktree och sedan skriva
där med `Edit` och `Write`. Det är inte mer än vad som redan går
via `Bash`.

Claude Code nekar bara när hooken svarar 2, så skyddet nekar när det inte kan avgöra: en okänd
roll, ett anrop som inte går att läsa, ett okänt verktyg eller en saknad projektkatalog.
Skriptet använder bara standardbiblioteket och `scripts/subagentskydd.py`, så att hooken kan
köras utan `uv`.
"""

# Så att skriptet går att läsa in med äldre python3, till exempel macOS egen 3.9.
from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

from subagentskydd import repots_rotter, skal_att_neka_kommando

TESTSKRIVARE = "testskrivare"
IMPLEMENTERARE = "implementerare"
EFTERARBETARE = "efterarbetare"
ROLLER = frozenset({TESTSKRIVARE, IMPLEMENTERARE, EFTERARBETARE})

# Verktyg som alla roller får använda. `SubagentHandback` lämnar svaret till sessionen som
# startade subagenten. Claude Code lägger till det själv, men det går genom hooken.
FRIA_VERKTYG = frozenset({"Read", "Grep", "Glob", "SubagentHandback"})
SKRIVVERKTYG = frozenset({"Edit", "Write"})
KODHALSOGRANSKNING = "mcp__codescene__code_health_review"
# De två som skriver filer granskar dem själva. Efterarbetaren skriver inga filer.
ROLLER_SOM_GRANSKAR_KODHALSA = frozenset({TESTSKRIVARE, IMPLEMENTERARE})

# Sökvägen räknas från roten i filens worktree och jämförs med små bokstäver, eftersom `Tests`
# och `tests` är samma katalog på ett filsystem som inte skiljer på stora och små bokstäver,
# till exempel macOS.
STYRANDE_DOKUMENT = frozenset({"specs", ".specify", ".claude", "claude.md"})
# Gits egna filer: en katalog i huvudklonen, en fil i en länkad worktree.
GIT_LEDET = ".git"
# Första led som ingen av de två skrivande rollerna får skriva under.
STANGT_FOR_BADA = STYRANDE_DOKUMENT | {GIT_LEDET}

# Inställningen med testfilernas mönster, i roten av filens worktree. Utan den är testfilerna
# allt under `tests/`. `*` och `?` matchar inom ett led, `**` över flera led.
OMRADEN_FIL = (".claude", "omraden.json")
STANDARD_TESTMONSTER = ("tests/**",)
JOKERTECKEN = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}

# Det testskrivaren och implementeraren inte får börja ett kommando med.
FORBJUDNA_KOMMANDON = (("git", "commit"), ("git", "push"), ("gh",))
# Tecknen som skiljer kommandona i en kedja, till exempel `;`, `&&`, `||`, `|` och radbrytning.
KEDJETECKEN = ";&|\n"
# Det som skiljer orden i ett kommando. Radbrytningen är inte med, den är ett kedjetecken.
MELLANRUM = " \t\r"

# Det efterarbetaren får göra på GitHub utöver att läsa, med flaggorna kommandot får ha.
# None betyder alla flaggor (beslut R3 punkt 6).
EFTERARBETARENS_GH_KOMMANDON: dict[tuple[str, str], frozenset[str] | None] = {
    ("issue", "create"): None,
    ("project", "item-edit"): None,
    ("issue", "edit"): frozenset(
        {"--title", "-t", "--body", "-b", "--parent", "--add-sub-issue", "--repo", "-R"}
    ),
}
NEKA = 2


def innersta_rot(upplost: Path, rotter: list[Path]) -> Path | None:
    """Den innersta roten som innehåller sökvägen, eller None om ingen gör det."""
    innehaller = [rot for rot in rotter if upplost.is_relative_to(rot)]
    if not innehaller:
        return None
    return max(innehaller, key=lambda rot: len(rot.parts))


def plats_i_repot(sokvag: str, projekt: Path) -> tuple[Path, tuple[str, ...]] | None:
    """Roten i den worktree där sökvägen ligger och ledet därifrån, eller None utanför repot.

    `~`, `..` och symboliska länkar löses upp först, så att `tests/../src/kod.py` ger
    `("src", "kod.py")`. En relativ sökväg räknas från projektkatalogen. Ligger en worktree
    inuti en annan räknas ledet från den inre, eftersom filen hör till den.
    """
    fullstandig = Path(sokvag).expanduser()
    if not fullstandig.is_absolute():
        fullstandig = projekt / fullstandig
    upplost = fullstandig.resolve()
    rot = innersta_rot(upplost, repots_rotter(projekt))
    if rot is None:
        return None
    return rot, upplost.relative_to(rot).parts


def monster_som_regex(monster: str) -> re.Pattern[str]:
    """Ett mönster som `**/*_test.go` som ett reguljärt uttryck för hela sökvägen."""
    delar = re.split(r"(\*\*/|\*\*|\*|\?)", monster.lower())
    return re.compile("".join(JOKERTECKEN.get(del_, re.escape(del_)) for del_ in delar))


def giltiga_testmonster(installning: object) -> tuple[str, ...] | None:
    """Mönstren under nyckeln `tester`, eller None om de inte är en lista med text."""
    monster = installning.get("tester") if isinstance(installning, dict) else None
    if not isinstance(monster, list) or not monster:
        return None
    if not all(isinstance(ett, str) for ett in monster):
        return None
    return tuple(monster)


def las_testmonster(rot: Path) -> tuple[str, ...] | None:
    """Testfilernas mönster för worktreen, eller None om inställningen inte går att läsa."""
    fil = rot.joinpath(*OMRADEN_FIL)
    if not fil.exists():
        return STANDARD_TESTMONSTER
    try:
        installning = json.loads(fil.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return giltiga_testmonster(installning)


def ar_testfil(led: tuple[str, ...], monster: tuple[str, ...]) -> bool:
    """Om sökvägen, med små bokstäver, matchar något av testfilernas mönster."""
    sokvag = "/".join(led).lower()
    return any(monster_som_regex(ett).fullmatch(sokvag) for ett in monster)


def skal_att_neka_omradet(roll: str, testfil: bool) -> str | None:
    """Skälet att neka rollen att skriva filen, eller None om den ligger i rollens område."""
    if roll == TESTSKRIVARE and not testfil:
        return "testskrivaren skriver bara i testfilerna (.claude/omraden.json)"
    if roll == IMPLEMENTERARE and testfil:
        return "implementeraren skriver inte i testfilerna (.claude/omraden.json)"
    return None


def skal_att_neka_skrivning(roll: str, sokvag: str, projekt: Path) -> str | None:
    """Skälet att neka Edit eller Write, eller None om filen ligger i rollens område."""
    if roll == EFTERARBETARE:
        return "efterarbetaren ändrar inga filer"
    plats = plats_i_repot(sokvag, projekt) if sokvag else None
    if not plats or not plats[1]:
        return "bara filer i repots worktrees"
    rot, led = plats
    if led[0].lower() in STANGT_FOR_BADA:
        return "ingen subagent skriver i de styrande dokumenten eller i .git"
    monster = las_testmonster(rot)
    if monster is None:
        return (
            ".claude/omraden.json går inte att läsa: "
            "den ska ha nyckeln tester med en lista med mönster"
        )
    return skal_att_neka_omradet(roll, ar_testfil(led, monster))


def ord_i_kedjan(kommando: str) -> list[str]:
    """Orden i kommandot med kedjetecknen som egna ord, eller en tom lista om det inte går.

    Ett kedjetecken inom citattecken hör till ordet och blir inget eget ord. `#` läses som ett
    vanligt tecken. Annars skulle tolken hoppa över kommentaren och radbrytningen efter den,
    så att kommandot på nästa rad inte blev ett eget kommando.
    """
    tolk = shlex.shlex(kommando, posix=True, punctuation_chars=KEDJETECKEN)
    tolk.commenters = ""
    tolk.whitespace = MELLANRUM
    tolk.whitespace_split = True
    try:
        return list(tolk)
    except ValueError:
        return []


def ar_kedjetecken(ordet: str) -> bool:
    """Sant om ordet bara består av kedjetecken, till exempel `&&`."""
    return all(tecken in KEDJETECKEN for tecken in ordet)


def delkommandon(kommando: str) -> list[list[str]]:
    """Kommandona i kedjan, vart och ett som en lista av ord. Tom om inget går att tolka."""
    delar: list[list[str]] = [[]]
    for ordet in ord_i_kedjan(kommando):
        if ar_kedjetecken(ordet):
            delar.append([])
        else:
            delar[-1].append(ordet)
    return [del_ for del_ in delar if del_]


def ar_forbjudet(ord_: list[str]) -> bool:
    """Sant om kommandot börjar med `git commit`, `git push` eller `gh`."""
    return any(tuple(ord_[: len(borjan)]) == borjan for borjan in FORBJUDNA_KOMMANDON)


def skal_att_neka_skrivande_roll(kommando: str) -> str | None:
    """Skälet att neka testskrivarens eller implementerarens Bash-kommando, eller None."""
    delar = delkommandon(kommando)
    if not delar:
        return "kommandot är tomt eller går inte att tolka"
    if any(ar_forbjudet(del_) for del_ in delar):
        return "inte git commit, git push eller gh, det gör huvudagenten"
    return None


def skal_att_neka_bash(roll: str, kommando: str) -> str | None:
    """Skälet att neka rollens Bash-kommando, eller None om det får köras.

    Efterarbetaren har samma spärrlista som förgranskaren och utforskaren, och får dessutom
    skapa och ändra kort och flytta dem på boarden (`EFTERARBETARENS_GH_KOMMANDON`).
    """
    if roll == EFTERARBETARE:
        return skal_att_neka_kommando(kommando, EFTERARBETARENS_GH_KOMMANDON)
    return skal_att_neka_skrivande_roll(kommando)


def skal_att_neka_kodhalsa(roll: str) -> str | None:
    """Testskrivaren och implementeraren, som skriver filer, kör kodhälsogranskningen."""
    if roll in ROLLER_SOM_GRANSKAR_KODHALSA:
        return None
    return "bara testskrivaren och implementeraren kör kodhälsogranskningen"


def skal_att_neka_verktyg(
    roll: str, verktyg: str, indata: dict[str, object], projekt: Path
) -> str | None:
    """Skälet att neka rollen verktyget med de här indata, eller None om det får köras."""
    if verktyg in FRIA_VERKTYG:
        return None
    if verktyg == KODHALSOGRANSKNING:
        return skal_att_neka_kodhalsa(roll)
    if verktyg == "Bash":
        return skal_att_neka_bash(roll, str(indata.get("command", "")))
    if verktyg in SKRIVVERKTYG:
        return skal_att_neka_skrivning(roll, str(indata.get("file_path", "")), projekt)
    return f"verktyget {verktyg or 'saknas'} är inte tillåtet"


def skal_att_neka_anrop(roll: str, anrop: dict[str, object], projekt: Path) -> str | None:
    """Skälet att neka verktygsanropet, eller None om det får köras."""
    if roll not in ROLLER:
        return f"rollen {roll or 'saknas'} är okänd"
    indata = anrop.get("tool_input")
    if not isinstance(indata, dict):
        return "anropet går inte att läsa"
    return skal_att_neka_verktyg(roll, str(anrop.get("tool_name", "")), indata, projekt)


def las_anrop() -> dict[str, object]:
    """Anropet från standard in, eller ett tomt anrop (som nekas) om det inte går att läsa."""
    try:
        anrop = json.load(sys.stdin)
    except ValueError:
        return {}
    return anrop if isinstance(anrop, dict) else {}


def main() -> int:
    roll = sys.argv[1] if len(sys.argv) > 1 else ""
    projekt = os.environ.get("CLAUDE_PROJECT_DIR", "")
    skal = skal_att_neka_anrop(roll, las_anrop(), Path(projekt)) if projekt else "projektet saknas"
    if skal is None:
        return 0
    print(f"Subagenten får bara arbeta i sitt område: {skal}.", file=sys.stderr)
    return NEKA


if __name__ == "__main__":
    sys.exit(main())
