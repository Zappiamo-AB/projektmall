"""Håller de läsande subagenterna till att läsa (beslut R3).

Subagenterna `forgranskare` och `utforskare` (`.claude/agents/`) ska bara läsa. Fältet `tools`
kan bara ge eller ta bort hela verktyg, så det här skriptet är en `PreToolUse`-hook i
agentdefinitionerna och gäller bara dem. Claude Code skickar anropet som JSON på standard in.
Skriptet svarar 0 för att tillåta och 2 för att neka, med skälet på standard fel.

`Bash` har en spärrlista, inte en tillåtlista (beslut R3). Läsande kommandon
tillåts med valfria flaggor, pipes, `&&`, `;`, `$(…)` och citattecken, och sökvägar prövas
inte. Kommandona på spärrlistan nekas, med ett skäl som namnger kommandot. Hooken prövar
kommandot i varje led i en kedja eller pipe, i en parentes, i `$(…)`, `<(…)` och backtick, och
efter tilldelningar som `FOO=1`. Uppdelningen gör `dela_upp` i `scripts/kommandotolk.py`. Den
hittar också kommandot

- efter ett skalord (`SKALORD`), i en funktion och i grenarna i `case`,
- efter ett omslag (`OMSLAG` och `EGNA_OMSLAG`), till exempel `… | xargs rm` och `env git push`,
- i ett annat skal: `bash -c '…'`, `eval '…'` och en heredoc som går till ett skal,
- efter `find -exec` och liknande flaggor.

Spärrlistan är exempel på det som ändrar repot, GitHub eller filer, inte allt som gör det:

- skrivande `git` (`GITS_SKRIVANDE_UNDERKOMMANDON`) och `git fetch` till en lokal gren,
- `gh` med andra underkommandon än de läsande (`GHS_LASANDE_UNDERKOMMANDON`), och `gh api`
  med en annan metod än GET, eller med fält utan `-X GET`,
- `rm`, `mv`, `cp` och `tee`, omdirigering till en fil (`2>/dev/null` och `2>&1` tillåts),
  `sed -i`, `find -exec` och de andra i `FINDS_FARLIGA_FLAGGOR`, och flaggorna i
  `FARLIGA_FLAGGOR`, som kör ett kommando eller skriver en fil, till exempel `--filter` i
  ugrep, som är `grep` i Claude Codes `Bash`.

Ett ord inom citattecken är bara text: `grep -n "git push" CLAUDE.md` tillåts. Inom dubbla
citattecken kör skalet ändå det som står i `$(…)` och backtick, så det prövas som ett eget
kommando. Klamrar som `{a,--filter=sh}` delas vid `{`, `,` och `}` när flaggorna prövas.
Också en kommentar, orden i en array, mönstren i `case` och villkoret i `[[ … ]]` är text. En
heredoc är text när den inte går till ett skal, men utan citattecken runt avgränsaren kör skalet
`$(…)` och backtick i den, och då prövas de. `command -v gh` tillåts, eftersom det inte kör
programmet.

`Read`, `Grep` och `Glob` får läsa i repot, i sessionens `tool-results/` och i sessionens
scratchpad. Repot är varje worktree som `git worktree list` visar från projektkatalogen
(`CLAUDE_PROJECT_DIR`), inte bara projektkatalogen (beslut R3). Går `git`
inte att köra, eller är projektkatalogen inte en av worktreerna, är bara projektkatalogen
repot. En relativ sökväg räknas från projektkatalogen. Sessionen känns igen på fälten
`session_id` och `transcript_path` i anropet: `tool-results/` ligger i
`<projektmapp>/<session_id>/` bredvid utskriften, och scratchpad i
`claude-<uid>/<projektmapp>/<session_id>/scratchpad` under tempkatalogen. Andra sessioners
mappar och filer utanför repots worktrees nekas. `scripts/omradesskydd.py` räknar repot på
samma sätt, med `repots_rotter` härifrån.

`SubagentHandback` släpps igenom. Med det lämnar subagenten sitt svar till sessionen som
startade den. Det läser och skriver inga filer.

Kända rester (beslut R3): spärrlistan går att komma runt, till exempel med `| sh`,
ett skript i ett annat språk eller ett kommandonamn som byggs ihop med `$(…)`. Det är
avsiktligt, eftersom hooken är ett skyddsräcke mot misstag och inte en gräns. `Bash` kan läsa
filer utanför repot, fast `Read` inte kan det. Dessutom finns de här:

- Kommandon som ändrar något men inte står på spärrlistan tillåts, till exempel `git rm`,
  `git restore`, `git clean`, `git pull`, `git add`, `git cherry-pick`, `git branch -D`,
  `git worktree remove`, `git config` med ett värde, `touch`, `mkdir`, `ln` och `chmod`.
- Ett kommandonamn med en variabel i (`$x push`, `git push$x`) prövas inte, och inte heller text
  som ett skal läser på andra sätt än ovan: `bash <<< '…'`, `env -S '…'` och en heredoc till en
  grupp eller loop där skalet står, som `{ bash; } <<'SLUT'`.
- Nästlade backtick med omvänt snedstreck (`` `echo \\`…\\`` ``) läses som text.
- `${x:-{a} #}` slutar vid den första `}`, som i bash. I zsh slutar det vid den sista, så där
  döljer `#` resten av raden.
- Ett `[[` eller `case` med citattecken eller omvänt snedstreck, eller efter en omdirigering
  (`>x [[ a; …`), läses som ett villkor eller mönster, fast skalet ser ett vanligt argument.
  Kommandot efter `;` prövas då inte.
- Omslag som inte står i listorna prövas inte, till exempel `npx` och `parallel`.

Claude Code nekar bara när hooken svarar 2, så skyddet nekar när det inte kan avgöra: ett anrop
som inte går att läsa, ett kommando som inte går att tolka, ett okänt verktyg eller en saknad
projektkatalog. Hookkommandot i agentdefinitionerna svarar 2 om skriptet kraschar eller inte
startar (`|| exit 2`). Skriptet använder bara standardbiblioteket och `scripts/kommandotolk.py`,
så att hooken kan köras utan `uv`. Efterarbetarens hook (`scripts/omradesskydd.py`) använder
samma spärrlista.
"""

# Hookarna kräver lägst Pythonversionen i .python-version (beslut R1).
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from kommandotolk import FIND_KOR, dela_upp, efter_flaggorna, programnamn

# --- Spärrlistan (beslut R3) ---

PROGRAM_SOM_ANDRAR_FILER = frozenset({"rm", "mv", "cp", "tee"})
GITS_SKRIVANDE_UNDERKOMMANDON = frozenset(
    {"commit", "push", "merge", "rebase", "reset", "checkout", "switch", "stash", "tag"}
)
# Flaggorna till `git` själv som tar nästa ord som värde, som `git -C ../annat-repo push`.
GITS_FLAGGOR_MED_VARDE = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace"})
GHS_LASANDE_UNDERKOMMANDON = frozenset(
    {"view", "list", "diff", "checks", "status", "field-list", "item-list"}
)
# `gh search …` och `gh status` läser, fast de inte har ett underkommando på listan ovan.
GHS_LASANDE_KOMMANDON = frozenset({"search", "status"})
# Flaggor som skickar fält till `gh api`. Utan `-X GET` gör de anropet till en POST.
GH_API_FALT = ("-f", "-F", "--field", "--raw-field", "--input")
FINDS_FARLIGA_FLAGGOR = FIND_KOR | {"-delete", "-fprint", "-fprint0", "-fprintf", "-fls"}
# Flaggor som kör ett kommando eller skriver en fil, oavsett kommando: `--filter` och
# `--save-config` i ugrep, `--pre` i rg, `--in-place` i sed, `--output` i git och
# `--upload-pack` i git fetch och ls-remote.
FARLIGA_FLAGGOR = (
    "--filter",
    "--save-config",
    "--pre",
    "--in-place",
    "--output",
    "--upload-pack",
)
# Omdirigeringar som inte skriver en fil: till /dev/null, och till en annan ström som `2>&1`.
OFARLIGT_MAL = "/dev/null"

# --- Read, Grep och Glob ---

# Fälten som är sökvägar. Grep har också `pattern`, men det är ett reguljärt uttryck.
SOKVAGSFALT = {"Read": ("file_path",), "Grep": ("path",), "Glob": ("path", "pattern")}
SESSIONS_ID = re.compile(r"[\w-]+")
# Katalogen som Claude Code lägger scratchpad under, i tempkatalogen: `claude-<uid>`.
CLAUDES_TEMPKATALOG = re.compile(r"claude-\d+")

# --- Repots worktrees (beslut R3) ---

# Raden i `git worktree list --porcelain` som har en worktrees rot, och hur många sekunder
# git får ta på sig innan hookarna räknar med bara projektkatalogen.
WORKTREE_RAD = "worktree "
GITS_TIDSGRANS = 5

# Verktyget som subagenten lämnar sitt svar med. Claude Code lägger till det själv, så det står
# inte i `tools` i agentdefinitionerna, men det går genom hooken som alla andra verktyg.
SVARSVERKTYG = "SubagentHandback"
NEKA = 2


# --- Reglerna i spärrlistan ---


def delar(ordet: str) -> list[str]:
    """Ordet delat vid klamrar och komman, som skalet gör `{a,--filter=sh}` till två ord."""
    return re.split(r"[{},]", ordet)


def farlig_flagga(ord_: list[str]) -> str | None:
    """Den första flaggan i `FARLIGA_FLAGGOR` i kommandot, med eller utan värde efter `=`."""
    for del_ in (del_ for ordet in ord_ for del_ in delar(ordet)):
        for flagga in FARLIGA_FLAGGOR:
            if del_ == flagga or del_.startswith(flagga + "="):
                return flagga
    return None


def git_underkommando(ord_: list[str]) -> list[str]:
    """Underkommandot och orden efter det, efter flaggorna till git själv."""
    return efter_flaggorna(ord_, GITS_FLAGGOR_MED_VARDE)


def skal_for_git(ord_: list[str]) -> str | None:
    """Skrivande git, och `git fetch` till en lokal gren som `git fetch origin main:main`."""
    resten = git_underkommando(ord_)
    underkommando = resten[0] if resten else ""
    if underkommando in GITS_SKRIVANDE_UNDERKOMMANDON:
        return f"git {underkommando} ändrar repot"
    hamtar_till_en_gren = any(":" in o for o in resten[1:] if not o.startswith("-"))
    if underkommando == "fetch" and hamtar_till_en_gren:
        return "git fetch till en lokal gren ändrar repot"
    return None


def metod_i_flaggan(ordet: str, nasta: str) -> str | None:
    """Metoden om ordet är `-X`, `-XPOST`, `--method` eller `--method=POST`, annars None."""
    if ordet in ("-X", "--method"):
        return nasta
    if ordet.startswith("--method="):
        return ordet[len("--method=") :]
    if ordet.startswith("-X"):
        return ordet[len("-X") :]
    return None


def gh_api_metod(ord_: list[str]) -> str | None:
    """Metoden som `gh api` anropas med, eller None om ingen står."""
    for plats, ordet in enumerate(ord_):
        nasta = ord_[plats + 1] if plats + 1 < len(ord_) else ""
        metod = metod_i_flaggan(ordet, nasta)
        if metod is not None:
            return metod.upper()
    return None


def gh_api_metod_med_standard(ord_: list[str]) -> str:
    """Metoden som `gh api` använder: den som står, annars POST med fält och GET utan."""
    metod = gh_api_metod(ord_)
    if metod is not None:
        return metod
    har_falt = any(ordet.startswith(GH_API_FALT) for ordet in ord_)
    return "POST" if har_falt else "GET"


def skal_for_gh_api(ord_: list[str]) -> str | None:
    """`gh api` får bara läsa, med metoden GET."""
    if gh_api_metod_med_standard(ord_) == "GET":
        return None
    return "gh api med en annan metod än GET ändrar GitHub"


def otillaten_flagga(ord_: list[str], flaggorna: frozenset[str]) -> str | None:
    """Den första flaggan som inte står i `flaggorna`, med eller utan värde efter `=`."""
    namnen = (ordet.split("=", 1)[0] for ordet in ord_[1:] if ordet.startswith("-"))
    return next((namnet for namnet in namnen if namnet not in flaggorna), None)


def skal_for_tillatet_gh(
    ord_: list[str], vag: list[str], flaggorna: frozenset[str] | None
) -> str | None:
    """Ett tillåtet `gh`-kommando nekas bara om det har en flagga utanför `flaggorna`."""
    if flaggorna is None:
        return None
    flagga = otillaten_flagga(ord_, flaggorna)
    if flagga is None:
        return None
    return f"gh {' '.join(vag)} får inte flaggan {flagga}"


def skal_for_gh(
    ord_: list[str], fler_tillatna: Mapping[tuple[str, str], frozenset[str] | None]
) -> str | None:
    """`gh` med läsande underkommandon, och de i `fler_tillatna`, som `("issue", "create")`.

    Värdet i `fler_tillatna` är flaggorna kommandot får ha, eller None när alla får det.
    """
    vag = [ordet for ordet in ord_[1:] if not ordet.startswith("-")][:2]
    if not vag or vag[0] in GHS_LASANDE_KOMMANDON:
        return None
    if vag[0] == "api":
        return skal_for_gh_api(ord_)
    underkommando = vag[1] if len(vag) > 1 else ""
    if underkommando in GHS_LASANDE_UNDERKOMMANDON:
        return None
    if tuple(vag) in fler_tillatna:
        return skal_for_tillatet_gh(ord_, vag, fler_tillatna[tuple(vag)])
    return f"gh {' '.join(vag)} ändrar GitHub"


def skal_for_sed(ord_: list[str]) -> str | None:
    """`sed -i`, också ihop med andra korta flaggor som `-ni` eller med ett suffix som `-i.bak`."""
    korta_flaggor = [o for o in ord_[1:] if o.startswith("-") and not o.startswith("--")]
    if any("i" in flaggor for flaggor in korta_flaggor):
        return "sed -i ändrar filer"
    return None


def skal_for_find(ord_: list[str]) -> str | None:
    for ordet in ord_[1:]:
        if ordet in FINDS_FARLIGA_FLAGGOR:
            return f"find {ordet} kör ett kommando eller ändrar filer"
    return None


REGLER_PER_PROGRAM = {"git": skal_for_git, "sed": skal_for_sed, "find": skal_for_find}


def skal_for_kommandot(
    ord_: list[str], fler_tillatna_gh: Mapping[tuple[str, str], frozenset[str] | None]
) -> str | None:
    """Skälet att neka ett kommando i kedjan, eller None om det inte står på spärrlistan."""
    program = programnamn(ord_[0]) if ord_ else ""
    if program in PROGRAM_SOM_ANDRAR_FILER:
        return f"{program} ändrar filer"
    flagga = farlig_flagga(ord_)
    if flagga is not None:
        return f"flaggan {flagga} kör ett kommando eller skriver en fil"
    if program == "gh":
        return skal_for_gh(ord_, fler_tillatna_gh)
    regel = REGLER_PER_PROGRAM.get(program)
    return regel(ord_) if regel else None


def ar_ofarlig_omdirigering(operator: str, mal: str) -> bool:
    """Sant om omdirigeringen läser, eller skriver till /dev/null eller en annan ström."""
    if ">" not in operator:
        return True
    return mal == OFARLIGT_MAL or (operator.endswith("&") and mal.isdigit())


def skal_for_omdirigeringar(omdirigeringar: list[tuple[str, str]]) -> str | None:
    for operator, mal in omdirigeringar:
        if not ar_ofarlig_omdirigering(operator, mal):
            return f"omdirigering till en fil ({operator} {mal}) skriver en fil"
    return None


def skal_att_neka_kommando(
    kommando: str, fler_tillatna_gh: Mapping[tuple[str, str], frozenset[str] | None] | None = None
) -> str | None:
    """Skälet att neka Bash-kommandot enligt spärrlistan, eller None om det får köras.

    `fler_tillatna_gh` är `gh`-kommandon som rollen får köra utöver de läsande, till exempel
    efterarbetarens `("issue", "create")`, med flaggorna de får ha (None: alla flaggor).
    """
    try:
        uppdelning = dela_upp(kommando)
    except ValueError:
        return "kommandot går inte att tolka"
    if not uppdelning.kommandon:
        return "kommandot är tomt"
    skalen = [skal_for_omdirigeringar(uppdelning.omdirigeringar)]
    tillatna = fler_tillatna_gh or {}
    skalen += [skal_for_kommandot(ord_, tillatna) for ord_ in uppdelning.kommandon]
    return next((skal for skal in skalen if skal), None)


def worktrees_enligt_git(projekt: Path) -> list[Path]:
    """Rötterna i worktreerna som git visar från projektkatalogen, eller en tom lista.

    `git` hittas via PATH. Listan är tom när git saknas, inte svarar i tid eller inte känner
    projektkatalogen som ett repo.
    """
    kommando = ["git", "-C", str(projekt), "worktree", "list", "--porcelain"]
    try:
        svar = subprocess.run(
            kommando, capture_output=True, text=True, check=False, timeout=GITS_TIDSGRANS
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if svar.returncode != 0:
        return []
    rader = svar.stdout.splitlines()
    return [
        Path(rad[len(WORKTREE_RAD) :]).resolve() for rad in rader if rad.startswith(WORKTREE_RAD)
    ]


def repots_rotter(projekt: Path) -> list[Path]:
    """Rötterna i repots alla worktrees, eller bara projektkatalogen om git inte känner den.

    Projektkatalogen ska själv vara en av worktreerna. Annars gäller bara den, så att en
    katalog inuti ett annat repo inte öppnar hela det repot.
    """
    projektets_rot = projekt.resolve()
    rotter = worktrees_enligt_git(projekt)
    if projektets_rot not in rotter:
        return [projektets_rot]
    return rotter


@dataclass(frozen=True)
class Lasbart:
    """Där Read, Grep och Glob får läsa: repots worktrees och sessionens mappar.

    `projekt` är projektkatalogen, som relativa sökvägar räknas från, och `rotter` är rötterna
    i repots alla worktrees (`repots_rotter`).
    """

    projekt: Path
    rotter: tuple[Path, ...]
    tool_results: Path | None
    scratchpad_led: tuple[str, ...]


def lasbart_for_anropet(anrop: dict[str, object], projekt: Path) -> Lasbart:
    """Repots worktrees, och sessionens mappar om anropet har `session_id` och `transcript_path`."""
    rotter = tuple(repots_rotter(projekt))
    session_id = anrop.get("session_id")
    utskrift = anrop.get("transcript_path")
    if not isinstance(session_id, str) or not SESSIONS_ID.fullmatch(session_id):
        return Lasbart(projekt, rotter, None, ())
    if not isinstance(utskrift, str) or not utskrift:
        return Lasbart(projekt, rotter, None, ())
    projektmapp = Path(utskrift).parent
    tool_results = projektmapp / session_id / "tool-results"
    return Lasbart(projekt, rotter, tool_results, (projektmapp.name, session_id, "scratchpad"))


def upplost(sokvag: str, projekt: Path) -> Path:
    """Sökvägen med `~`, `..` och symboliska länkar upplösta, räknat från projektet."""
    fullstandig = Path(sokvag).expanduser()
    if not fullstandig.is_absolute():
        fullstandig = projekt / fullstandig
    return fullstandig.resolve()


def ligger_i_scratchpad(sokvag: Path, lasbart: Lasbart) -> bool:
    """Sant om sökvägen ligger i `claude-<uid>/<projektmapp>/<session_id>/scratchpad`."""
    led = sokvag.parts
    antal = len(lasbart.scratchpad_led)
    for plats in range(1, len(led) - antal + 1):
        if antal and led[plats : plats + antal] == lasbart.scratchpad_led:
            return CLAUDES_TEMPKATALOG.fullmatch(led[plats - 1]) is not None
    return False


def far_lasas(sokvag: str, lasbart: Lasbart) -> bool:
    """Sant om sökvägen ligger i en av repots worktrees, i sessionens tool-results/ eller i
    dess scratchpad."""
    fullstandig = upplost(sokvag, lasbart.projekt)
    if any(fullstandig.is_relative_to(rot) for rot in lasbart.rotter):
        return True
    if lasbart.tool_results and fullstandig.is_relative_to(lasbart.tool_results.resolve()):
        return True
    return ligger_i_scratchpad(fullstandig, lasbart)


def skal_att_neka_lasning(verktyg: str, indata: dict[str, object], lasbart: Lasbart) -> str | None:
    """Skälet att neka Read, Grep eller Glob, eller None om sökvägarna får läsas."""
    sokvagar = [str(indata[f]) for f in SOKVAGSFALT[verktyg] if f in indata]
    if all(far_lasas(s, lasbart) for s in sokvagar):
        return None
    return "bara filer i repots worktrees och i sessionens tool-results/ och scratchpad"


def skal_att_neka_anrop(anrop: dict[str, object], projekt: Path) -> str | None:
    """Skälet att neka verktygsanropet, eller None om det får köras."""
    verktyg = str(anrop.get("tool_name", ""))
    indata = anrop.get("tool_input")
    if not isinstance(indata, dict):
        return "anropet går inte att läsa"
    if verktyg == SVARSVERKTYG:
        return None
    if verktyg == "Bash":
        return skal_att_neka_kommando(str(indata.get("command", "")))
    if verktyg in SOKVAGSFALT:
        return skal_att_neka_lasning(verktyg, indata, lasbart_for_anropet(anrop, projekt))
    return f"verktyget {verktyg or 'saknas'} är inte tillåtet"


def las_anrop() -> dict[str, object]:
    """Anropet från standard in, eller ett tomt anrop (som nekas) om det inte går att läsa."""
    try:
        anrop = json.load(sys.stdin)
    except ValueError:
        return {}
    return anrop if isinstance(anrop, dict) else {}


def main() -> int:
    projekt = os.environ.get("CLAUDE_PROJECT_DIR", "")
    skal = skal_att_neka_anrop(las_anrop(), Path(projekt)) if projekt else "projektet saknas"
    if skal is None:
        return 0
    print(f"Subagenten får bara läsa: {skal}.", file=sys.stderr)
    return NEKA


if __name__ == "__main__":
    sys.exit(main())
