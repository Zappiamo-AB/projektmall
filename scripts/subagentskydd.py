"""Håller de läsande subagenterna till att läsa (beslut R3).

Subagenterna `forgranskare` och `utforskare` (`.claude/agents/`) ska bara läsa. Fältet `tools`
kan bara ge eller ta bort hela verktyg, så det här skriptet är en `PreToolUse`-hook i
agentdefinitionerna och gäller bara dem. Claude Code skickar anropet som JSON på standard in.
Skriptet svarar 0 för att tillåta och 2 för att neka, med skälet på standard fel.

`Bash` har en spärrlista, inte en tillåtlista (beslut R3). Läsande kommandon
tillåts med valfria flaggor, pipes, `&&`, `;`, `$(…)` och citattecken, och sökvägar prövas
inte. Kommandona på spärrlistan nekas, med ett skäl som namnger kommandot. Hooken prövar
kommandot i varje led i en kedja eller pipe, i en parentes, i `$(…)`, `<(…)` och backtick, och
efter tilldelningar som `FOO=1`. Den prövar också kommandot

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
Också en kommentar, orden i en array och mönstren i `case` är text. En heredoc är text när den
inte går till ett skal, men utan citattecken runt avgränsaren kör skalet `$(…)` och backtick i
den, och då prövas de. `command -v gh` tillåts, eftersom det inte kör programmet.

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
- Ett kommandonamn i en variabel (`$x push`) prövas inte, och inte heller text som ett skal
  läser på andra sätt än ovan: `bash <<< '…'`, `env -S '…'` och en heredoc till en grupp eller
  loop där skalet står, som `{ bash; } <<'SLUT'`.
- Omslag som inte står i listorna prövas inte, till exempel `npx` och `parallel`.

Claude Code nekar bara när hooken svarar 2, så skyddet nekar när det inte kan avgöra: ett anrop
som inte går att läsa, ett kommando som inte går att tolka, ett okänt verktyg eller en saknad
projektkatalog. Hookkommandot i agentdefinitionerna svarar 2 om skriptet kraschar eller inte
startar (`|| exit 2`). Skriptet använder bara standardbiblioteket, så att hooken kan köras utan
`uv`. Efterarbetarens hook (`scripts/omradesskydd.py`) använder samma spärrlista, och
testskrivarens och implementerarens delar upp kommandot med `dela_upp` härifrån.
"""

# Hookarna kräver lägst Pythonversionen i .python-version (beslut R1).
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

# --- Så delas ett kommando i ord och kommandon ---

# Det som skiljer orden i ett kommando utanför citattecken.
MELLANRUM = " \t\r"
# Tecken som skiljer kommandon (`;`, `&&`, `||`, `|`, radbrytning) eller styr om in- och utdata
# (`<`, `>`).
OPERATORTECKEN = ";&|<>\n"
OMDIRIGERING = re.compile(r"<<<|<<-?|&>>?|>>|>&|>\||<&|<>|[<>]")
HEREDOC = frozenset({"<<", "<<-"})
# Ordet efter `<<`, med sina citattecken. De avgör om skalet kör `$(…)` i texten.
AVGRANSARE = re.compile(r"""[ \t]*((?:'[^']*'|"[^"]*"|\\.|[^\s;&|<>()'"\\])+)""")
CITATTECKEN = re.compile(r"""['"\\]""")
PARENTESER = "()"
PARENTESERNAS_DJUP = {"(": 1, ")": -1}
# Början på en array, som `x=` i `x=(a b)`, och parenteserna i `namn() { …; }`.
ARRAY = re.compile(r"[A-Za-z_]\w*(?:\[[^]]*\])?\+?=")
FUNKTIONENS_PARENTESER = re.compile(r"\([ \t]*\)")
# I `case` slutar en gren med `;;`, `;&` eller `;;&`. Mellan mönstren står de här tecknen.
CASEGRENENS_SLUT = re.compile(r";;&?|;&")
MONSTRETS_SKILJETECKEN = MELLANRUM + "(|;&<>"
ESAC = re.compile(r"esac(?![^\s;&|<>()])")
# Tecknen som omvänt snedstreck skyddar inom dubbla citattecken. Före andra tecken står det kvar.
SKYDDAS_I_DUBBELT_CITAT = '$`"\\\n'
BACKTICK = "`"
SUBSTITUTION = "$("
PROCESSUBSTITUTION = "<("

# --- Det som kan stå före ett kommando eller köra det ---

TILLDELNING = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\[[^]]*\])?\+?=")
SKALORD = frozenset({"if", "then", "elif", "else", "while", "until", "do", "{", "!", "coproc"})
# Omslagen kör kommandot efter sina egna flaggor. Värdet är flaggorna som tar nästa ord som
# värde. Omslagen med ett eget sätt att läsa orden står i `EGNA_OMSLAG`.
OMSLAG: dict[str, frozenset[str]] = {
    "builtin": frozenset(),
    "caffeinate": frozenset({"-t", "-w"}),
    "env": frozenset({"-u", "-C", "-P", "--unset", "--chdir"}),
    "exec": frozenset({"-a"}),
    "nice": frozenset({"-n", "--adjustment"}),
    "nocorrect": frozenset(),
    "noglob": frozenset(),
    "nohup": frozenset(),
    "setsid": frozenset(),
    "stdbuf": frozenset({"-i", "-o", "-e", "--input", "--output", "--error"}),
    "sudo": frozenset(
        {"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-r", "-t", "-U"}
        | {"--user", "--group", "--host", "--prompt", "--close-from", "--chdir", "--chroot"}
        | {"--command-timeout", "--role", "--type", "--other-user"}
    ),
    "time": frozenset({"-o", "-f", "--output", "--format"}),
    "xargs": frozenset(
        {"-n", "-I", "-L", "-P", "-s", "-E", "-d", "-a", "-J", "-R", "-S"}
        | {"--max-args", "--max-procs", "--max-chars", "--delimiter", "--arg-file"}
    ),
}
TIMEOUTS_FLAGGOR_MED_VARDE = frozenset({"-s", "-k", "--signal", "--kill-after"})
# Enligt `uv run --help`.
UVS_FLAGGOR_MED_VARDE = frozenset(
    {"-w", "--with", "--with-editable", "--with-requirements", "--env-file", "--package"}
    | {"--extra", "--no-extra", "--group", "--no-group", "--only-group", "--no-editable-package"}
    | {"-p", "--python", "--python-platform", "--directory", "--project", "--config-file"}
    | {"-i", "--index-url", "--index", "--default-index", "--extra-index-url", "-f"}
    | {"--find-links", "--index-strategy", "--keyring-provider", "-P", "--upgrade-package"}
    | {"--upgrade-group", "--resolution", "--prerelease", "--prerelease-package"}
    | {"--fork-strategy", "--exclude-newer", "--exclude-newer-package", "--no-sources-package"}
    | {"--reinstall-package", "--link-mode", "-C", "--config-setting"}
    | {"--config-settings-package", "--no-build-isolation-package", "--no-build-package"}
    | {"--no-binary-package", "--cache-dir", "--refresh-package", "--color", "--tls-ca-store"}
    | {"--allow-insecure-host"}
)
# `command -v` och `-V`, också ihop med `-p`.
FRAGAR_EFTER_PROGRAM = re.compile(r"-p*[vV][pvV]*")
SKAL = frozenset({"bash", "sh", "zsh", "dash", "ksh"})
SKALETS_FLAGGOR_MED_VARDE = frozenset({"-o", "-O", "--rcfile", "--init-file"})
# `-c` kör nästa ord som text, och `-s` läser kommandon från standard in. Också som `-lc`.
C_FLAGGA = re.compile(r"-\w*c\w*")
S_FLAGGA = re.compile(r"-\w*s\w*")
FIND_KOR = frozenset({"-exec", "-execdir", "-ok", "-okdir"})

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


@dataclass
class Kommando:
    """Orden i ett kommando, och texten i de heredocar som kommandot läser."""

    ord_: list[str] = field(default_factory=list)
    indata: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Heredoc:
    """En heredoc som har öppnats med `<<`. Texten börjar efter nästa radbrytning."""

    kommando: Kommando
    avgransare: str
    citerad: bool
    utan_tabbar: bool


@dataclass
class Niva:
    """Det som läses just nu: kommandoraden, eller det som står inne i en `$(…)` eller backtick.

    `slut` är tecknet som avslutar nivån, tomt för kommandoraden. `ar_lista` är sant i en array,
    där orden är värden och inte kommandon. `i_monster` är sant där ett mönster i `case` står.
    """

    slut: str = ""
    ar_lista: bool = False
    tecken: list[str] = field(default_factory=list)
    har_ord: bool = False
    kommando: Kommando = field(default_factory=Kommando)
    vantar_pa_mal: str | None = None
    djup: int = 0
    oppna_case: int = 0
    i_monster: bool = False

    def glom_ordet(self) -> None:
        self.tecken, self.har_ord = [], False


class Tolk:
    """Delar en kommandorad i kommandon och ord, ungefär som skalet gör.

    Ett kommando inne i `$(…)`, `<(…)` eller backtick blir ett eget kommando, också inom dubbla
    citattecken. Inom enkla citattecken är allt text, och en kommentar med `#` hoppas över fram
    till radbrytningen. Texten i en heredoc hör till kommandot som läser den. Skalet kör `$(…)`
    och backtick i den om avgränsaren saknar citattecken. Ett citattecken som inte stängs ger
    `ValueError`. `las_till_slutet` läser texten till `kommandon` och `omdirigeringar`.
    """

    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0
        self.niva = Niva()
        self.kommandon: list[Kommando] = []
        self.omdirigeringar: list[tuple[str, str]] = []
        self.oppna_heredocar: list[Heredoc] = []

    def aktuellt_tecken(self) -> str:
        """Tecknet där tolken står, eller en tom sträng i slutet av texten."""
        return self.text[self.pos : self.pos + 1]

    def las_till_slutet(self) -> None:
        """Läser utanför citattecken till nivåns slut, eller till textens slut om det är tomt."""
        while self.pos < len(self.text):
            if self.ar_vid_slutet():
                self.pos += 1
                self.avsluta_kommando()
                return
            self.las_tecken()
        if self.niva.slut:
            raise ValueError(f"{self.niva.slut} saknas")
        self.avsluta_kommando()

    def ar_vid_slutet(self) -> bool:
        """Sant om tolken står på nivåns slut, och inte i en parentes eller ett mönster i den."""
        ar_inne_i_nagot = self.niva.djup != 0 or self.niva.i_monster
        return not ar_inne_i_nagot and self.aktuellt_tecken() == self.niva.slut

    def las_tecken(self) -> None:
        tecken = self.aktuellt_tecken()
        if tecken == "#" and not self.niva.har_ord:
            self.las_kommentar()
        elif self.niva.i_monster:
            self.las_monstertecken(tecken)
        elif tecken in MELLANRUM:
            self.avsluta_ord()
            self.pos += 1
        elif tecken in OPERATORTECKEN:
            self.las_operator(tecken)
        elif tecken in PARENTESER:
            self.las_parentes(tecken)
        else:
            self.las_ordtecken(tecken)

    def las_kommentar(self) -> None:
        """Hoppar över kommentaren. I backtick slutar den också vid det avslutande backticken."""
        stopp = "\n" + (BACKTICK if self.niva.slut == BACKTICK else "")
        while self.pos < len(self.text) and self.text[self.pos] not in stopp:
            self.pos += 1

    def las_ordtecken(self, tecken: str) -> None:
        if tecken == "'":
            self.las_enkelt_citat()
        elif tecken == '"':
            self.las_dubbelt_citat()
        elif tecken == "\\":
            self.las_skyddat_tecken()
        elif self.borjar_substitution():
            self.las_substitution()
        else:
            self.lagg_till(tecken)
            self.pos += 1

    def lagg_till(self, text: str) -> None:
        self.niva.tecken.append(text)
        self.niva.har_ord = True

    def avsluta_ord(self) -> None:
        """Lägger ordet till kommandot, eller som mål för en omdirigering som väntar på ett."""
        if not self.niva.har_ord:
            return
        ordet = "".join(self.niva.tecken)
        self.niva.glom_ordet()
        if self.niva.vantar_pa_mal is None:
            self.niva.kommando.ord_.append(ordet)
            self.borja_case_efter(ordet)
            return
        self.omdirigeringar.append((self.niva.vantar_pa_mal, ordet))
        self.niva.vantar_pa_mal = None

    def avsluta_kommando(self) -> None:
        self.avsluta_ord()
        if self.niva.vantar_pa_mal is not None:
            self.omdirigeringar.append((self.niva.vantar_pa_mal, ""))
            self.niva.vantar_pa_mal = None
        kommando = self.niva.kommando
        self.niva.kommando = Kommando()
        if kommando.ord_ and not self.niva.ar_lista:
            self.kommandon.append(kommando)
        if kommando.ord_[:1] == ["esac"] and self.niva.oppna_case:
            self.niva.oppna_case -= 1

    # --- Operatorer, omdirigeringar och heredocar ---

    def las_operator(self, tecken: str) -> None:
        if self.text.startswith(PROCESSUBSTITUTION, self.pos):
            self.las_inre(PROCESSUBSTITUTION, ")")
            return
        omdirigering = OMDIRIGERING.match(self.text, self.pos)
        if omdirigering:
            self.pos = omdirigering.end()
            self.borja_omdirigering(omdirigering.group())
        elif tecken == "\n":
            self.avsluta_kommando()
            self.las_radbrytning()
        else:
            self.las_skiljetecken()

    def las_skiljetecken(self) -> None:
        """`;`, `&` eller `|`. I `case` börjar ett nytt mönster efter `;;`."""
        self.avsluta_kommando()
        i_case = self.niva.oppna_case > 0
        grenens_slut = CASEGRENENS_SLUT.match(self.text, self.pos) if i_case else None
        self.niva.i_monster = grenens_slut is not None
        self.pos = grenens_slut.end() if grenens_slut else self.pos + 1

    def borja_omdirigering(self, operator: str) -> None:
        """Siffrorna direkt före operatorn, som 2 i `2>`, är en ström och inget ord."""
        if "".join(self.niva.tecken).isdigit():
            self.niva.glom_ordet()
        self.avsluta_ord()
        avgransare = AVGRANSARE.match(self.text, self.pos) if operator in HEREDOC else None
        if avgransare is None:
            self.niva.vantar_pa_mal = operator
            return
        self.pos = avgransare.end()
        self.oppna_heredoc(operator, avgransare.group(1))

    def oppna_heredoc(self, operator: str, avgransare: str) -> None:
        utan_citattecken = CITATTECKEN.sub("", avgransare)
        self.oppna_heredocar.append(
            Heredoc(
                kommando=self.niva.kommando,
                avgransare=utan_citattecken,
                citerad=utan_citattecken != avgransare,
                utan_tabbar=operator == "<<-",
            )
        )

    def las_radbrytning(self) -> None:
        """Läser radbrytningen, och texten i heredocarna som öppnades på raden före den."""
        self.pos += 1
        oppna, self.oppna_heredocar = self.oppna_heredocar, []
        for heredoc in oppna:
            text = self.las_heredoc(heredoc)
            heredoc.kommando.indata.append(text)
            if not heredoc.citerad:
                self.las_expanderad_text(text)

    def las_heredoc(self, heredoc: Heredoc) -> str:
        """Raderna fram till avgränsaren, eller till textens slut om den saknas."""
        rader: list[str] = []
        while self.pos < len(self.text):
            radslut = self.text.find("\n", self.pos)
            rad = self.text[self.pos : radslut if radslut >= 0 else None]
            self.pos += len(rad) + 1
            if heredoc.utan_tabbar:
                rad = rad.lstrip("\t")
            if rad == heredoc.avgransare:
                break
            rader.append(rad)
        return "\n".join(rader)

    def las_expanderad_text(self, text: str) -> None:
        """Läser texten som inom dubbla citattecken: bara `$(…)` och backtick är kommandon."""
        inre = Tolk(text)
        while inre.aktuellt_tecken():
            inre.las_tecken_i_dubbelt_citat()
        self.kommandon += inre.kommandon
        self.omdirigeringar += inre.omdirigeringar

    # --- Parenteser, arrayer, aritmetik och case ---

    def las_parentes(self, tecken: str) -> None:
        if ARRAY.fullmatch("".join(self.niva.tecken)) and tecken == "(":
            self.las_inre("(", ")", ar_lista=True)
            return
        if self.las_aritmetik(self.pos):
            return
        funktion = FUNKTIONENS_PARENTESER.match(self.text, self.pos)
        if funktion:
            # Namnet före `()` är funktionens, inte ett kommando som körs.
            self.niva.glom_ordet()
            self.niva.kommando = Kommando()
            self.pos = funktion.end()
            return
        self.avsluta_kommando()
        self.niva.djup += 1 if tecken == "(" else -1
        self.pos += 1

    def las_aritmetik(self, borjan: int) -> bool:
        """Läser `((…))` om det står på `borjan`. Där är `<<` och `>` räknesätt."""
        slut = self.aritmetikens_slut(borjan)
        if slut is None:
            return False
        self.las_expanderad_text(self.text[borjan + 2 : slut])
        self.lagg_till("((")
        self.pos = slut + 2
        return True

    def aritmetikens_slut(self, borjan: int) -> int | None:
        """Platsen för `))`, eller None om parenteserna är nästlade kommandon, som `((a); b)`."""
        if not self.text.startswith("((", borjan):
            return None
        djup = 0
        for plats in range(borjan, len(self.text)):
            djup += PARENTESERNAS_DJUP.get(self.text[plats], 0)
            if djup == 1 and plats > borjan:
                return plats if self.text.startswith("))", plats) else None
        return None

    def borja_case_efter(self, ordet: str) -> None:
        """Efter `case <ord> in` följer ett mönster, inte ett kommando."""
        if ordet != "in":
            return
        karna = karnan(self.niva.kommando.ord_)
        if karna[:1] == ["case"] and len(karna) == 3:
            self.niva.kommando = Kommando()
            self.niva.oppna_case += 1
            self.niva.i_monster = True

    def las_monstertecken(self, tecken: str) -> None:
        """Läser mönstret i `case` till och med `)`, eller `esac` som avslutar."""
        if tecken == "\n":
            self.las_radbrytning()
        elif tecken == ")":
            self.niva.glom_ordet()
            self.niva.i_monster = False
            self.pos += 1
        elif tecken in MONSTRETS_SKILJETECKEN:
            self.pos += 1
        elif not self.niva.har_ord and ESAC.match(self.text, self.pos):
            self.pos += len("esac")
            self.niva.i_monster = False
            self.niva.oppna_case -= 1
        else:
            self.las_ordtecken(tecken)

    # --- Citattecken och substitutioner ---

    def las_enkelt_citat(self) -> None:
        slut = self.text.find("'", self.pos + 1)
        if slut < 0:
            raise ValueError("' saknas")
        self.lagg_till(self.text[self.pos + 1 : slut])
        self.pos = slut + 1

    def las_dubbelt_citat(self) -> None:
        self.pos += 1
        self.niva.har_ord = True
        while self.aktuellt_tecken() != '"':
            self.las_tecken_i_dubbelt_citat()
        self.pos += 1

    def las_tecken_i_dubbelt_citat(self) -> None:
        tecken = self.aktuellt_tecken()
        if not tecken:
            raise ValueError('" saknas')
        if tecken == "\\":
            self.las_skyddat_tecken_i_dubbelt_citat()
        elif self.borjar_substitution():
            self.las_substitution()
        else:
            self.lagg_till(tecken)
            self.pos += 1

    def las_skyddat_tecken(self) -> None:
        """Utanför citattecken är tecknet efter `\\` text. `\\` och radbrytning fortsätter raden."""
        nasta = self.text[self.pos + 1 : self.pos + 2]
        if nasta != "\n":
            self.lagg_till(nasta)
        self.pos += 2

    def las_skyddat_tecken_i_dubbelt_citat(self) -> None:
        nasta = self.text[self.pos + 1 : self.pos + 2]
        if nasta and nasta in SKYDDAS_I_DUBBELT_CITAT:
            self.lagg_till(nasta)
            self.pos += 2
            return
        self.lagg_till("\\")
        self.pos += 1

    def borjar_substitution(self) -> bool:
        return self.aktuellt_tecken() == BACKTICK or self.text.startswith(SUBSTITUTION, self.pos)

    def las_substitution(self) -> None:
        """Läser det som står i `$(…)` eller backtick som egna kommandon."""
        if self.aktuellt_tecken() == BACKTICK:
            self.las_inre(BACKTICK, BACKTICK)
        elif not self.las_aritmetik(self.pos + 1):
            self.las_inre(SUBSTITUTION, ")")

    def las_inre(self, oppning: str, slut: str, ar_lista: bool = False) -> None:
        """Läser en egen nivå från `oppning` till `slut`. Den blir en del av det yttre ordet."""
        self.pos += len(oppning)
        yttre = self.niva
        self.niva = Niva(slut=slut, ar_lista=ar_lista)
        self.las_till_slutet()
        self.niva = yttre
        self.niva.har_ord = True


# --- Kommandot efter skalord och omslag, i ett annat skal och i find -exec ---


def programnamn(ordet: str) -> str:
    """Namnet utan katalogen, som `git` i `/usr/bin/git`."""
    return ordet.rsplit("/", 1)[-1]


def tar_nasta_ord(flagga: str, med_varde: frozenset[str]) -> bool:
    """Sant om flaggans värde är nästa ord: `-n 1` och `-0n 1`, men inte `-n1` eller `--x=1`."""
    if flagga.startswith("--"):
        return flagga in med_varde
    platser = [plats for plats, tecken in enumerate(flagga) if f"-{tecken}" in med_varde]
    return bool(platser) and platser[0] == len(flagga) - 1


def efter_flaggorna(ord_: list[str], med_varde: frozenset[str]) -> list[str]:
    """Orden efter programmet och dess egna flaggor. `med_varde` är de som tar nästa ord."""
    plats = 1
    while plats < len(ord_) and ord_[plats].startswith("-"):
        if ord_[plats] == "--":
            return ord_[plats + 1 :]
        plats += 2 if tar_nasta_ord(ord_[plats], med_varde) else 1
    return ord_[plats:]


def flaggorna_fore(ord_: list[str], resten: list[str]) -> list[str]:
    """Programmets egna flaggor: orden mellan programmet och `resten`."""
    return ord_[1 : len(ord_) - len(resten)]


def efter_command(ord_: list[str]) -> list[str]:
    """`command -v gh` frågar bara var programmet finns, och kör det inte."""
    resten = efter_flaggorna(ord_, frozenset())
    fragar = any(FRAGAR_EFTER_PROGRAM.fullmatch(f) for f in flaggorna_fore(ord_, resten))
    return [] if fragar else resten


def efter_uv(ord_: list[str]) -> list[str]:
    """Kommandot efter `uv run`. Övriga kommandon i uv är inget omslag."""
    resten = efter_flaggorna(ord_, UVS_FLAGGOR_MED_VARDE)
    return efter_flaggorna(resten, UVS_FLAGGOR_MED_VARDE) if resten[:1] == ["run"] else ord_


def efter_timeout(ord_: list[str]) -> list[str]:
    """Kommandot efter tiden i `timeout -s KILL 5m git push`."""
    return efter_flaggorna(ord_, TIMEOUTS_FLAGGOR_MED_VARDE)[1:]


EGNA_OMSLAG = {
    "command": efter_command,
    "uv": efter_uv,
    "timeout": efter_timeout,
    "gtimeout": efter_timeout,
}


def utan_ett_forled(ord_: list[str]) -> list[str]:
    """Kommandot utan det första förledet: en tilldelning, ett skalord eller ett omslag."""
    forsta = ord_[0]
    if TILLDELNING.match(forsta) or forsta in SKALORD:
        return ord_[1:]
    if forsta == "function":
        return ord_[2:]
    namn = programnamn(forsta)
    if namn in EGNA_OMSLAG:
        return EGNA_OMSLAG[namn](ord_)
    if namn in OMSLAG:
        return efter_flaggorna(ord_, OMSLAG[namn])
    return ord_


def karnan(ord_: list[str]) -> list[str]:
    """Kommandot som körs, som `git push` i `do FOO=1 env git push`. Tomt om inget körs."""
    while ord_:
        kortad = utan_ett_forled(ord_)
        if len(kortad) == len(ord_):
            return ord_
        ord_ = kortad
    return []


def texter_till_skalet(ord_: list[str], indata: list[str]) -> list[str]:
    """Texterna som `bash -c '…'` kör, eller som skalet läser från en heredoc utan skript."""
    resten = efter_flaggorna(ord_, SKALETS_FLAGGOR_MED_VARDE)
    flaggor = flaggorna_fore(ord_, resten)
    if any(C_FLAGGA.fullmatch(flagga) for flagga in flaggor):
        return resten[:1]
    laser_indata = not resten or any(S_FLAGGA.fullmatch(flagga) for flagga in flaggor)
    return indata if laser_indata else []


def texter_som_kors(ord_: list[str], indata: list[str]) -> list[str]:
    """Texterna som kommandot kör som egna kommandorader."""
    program = programnamn(ord_[0]) if ord_ else ""
    if program == "eval":
        return [" ".join(efter_flaggorna(ord_, frozenset()))]
    return texter_till_skalet(ord_, indata) if program in SKAL else []


def till_slutet_av_exec(ord_: list[str]) -> list[str]:
    """Orden fram till `;` eller `{} +`, som avslutar kommandot efter `-exec`."""
    for plats, ordet in enumerate(ord_):
        if ordet == ";" or ord_[plats : plats + 2] == ["{}", "+"]:
            return ord_[:plats]
    return ord_


def finds_kommandon(ord_: list[str]) -> list[list[str]]:
    """Kommandona som `find` kör med `-exec` och liknande flaggor."""
    if not ord_ or programnamn(ord_[0]) != "find":
        return []
    return [
        till_slutet_av_exec(ord_[plats + 1 :])
        for plats, ordet in enumerate(ord_)
        if ordet in FIND_KOR
    ]


@dataclass
class Uppdelning:
    """Allt som en kommandorad kör, också i ett annat skal, och omdirigeringarna.

    Varje kommando är orden utan citattecken, skalord och omslag. Det är tomt när inget körs,
    som i `command -v gh`.
    """

    kommandon: list[list[str]] = field(default_factory=list)
    omdirigeringar: list[tuple[str, str]] = field(default_factory=list)

    def las_in(self, text: str) -> None:
        tolk = Tolk(text)
        tolk.las_till_slutet()
        self.omdirigeringar += tolk.omdirigeringar
        for kommando in tolk.kommandon:
            self.lagg_till(kommando.ord_, kommando.indata)

    def lagg_till(self, ord_: list[str], indata: list[str]) -> None:
        karna = karnan(ord_)
        self.kommandon.append(karna)
        for inre in finds_kommandon(karna):
            self.lagg_till(inre, indata)
        for text in texter_som_kors(karna, indata):
            self.las_in(text)


def dela_upp(kommando: str) -> Uppdelning:
    """Kommandona som kommandoraden kör. Går den inte att tolka blir det `ValueError`."""
    uppdelning = Uppdelning()
    uppdelning.las_in(kommando)
    return uppdelning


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
