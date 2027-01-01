"""Delar upp ett skalkommando i kommandona som körs, för subagenternas hookar (beslut R3).

`dela_upp` ger varje kommando i en kommandorad utan citattecken, skalord, tilldelningar och
omslag, också det som körs i `$(…)`, i ett annat skal och efter `find -exec`, och
omdirigeringarna. Vad rollerna får köra avgör `scripts/subagentskydd.py` och
`scripts/omradesskydd.py`. Det som tolken inte ser står bland de kända resterna i
`scripts/subagentskydd.py`.

Modulen använder bara standardbiblioteket, så att hookarna kan köras utan `uv`.
"""

# Hookarna kräver lägst Pythonversionen i .python-version (beslut R1).
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import cached_property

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
PARENTES = re.compile(r"[()]")
# Början på en array, som `x=` i `x=(a b)`, och parenteserna i `namn() { …; }`.
ARRAY = re.compile(r"[A-Za-z_]\w*(?:\[[^]]*\])?\+?=")
FUNKTIONENS_PARENTESER = re.compile(r"\([ \t]*\)")
# I `case` slutar en gren med `;;`, `;&` eller `;;&`. Mellan mönstren står de här tecknen.
CASEGRENENS_SLUT = re.compile(r";;&?|;&")
MONSTRETS_SKILJETECKEN = MELLANRUM + "(|;&<>"
ESAC = re.compile(r"esac(?![^\s;&|<>()])")
# I `[[ … ]]` skiljer tecknen ord men inte kommandon. Villkoret slutar med ordet `]]`.
VILLKORETS_SKILJETECKEN = MELLANRUM + "();&|<>"
VILLKORETS_SLUT = re.compile(r"\]\](?![^\s;&|<>()`])")
# Tecknen som omvänt snedstreck skyddar inom dubbla citattecken. Före andra tecken står det kvar.
SKYDDAS_I_DUBBELT_CITAT = '$`"\\\n'
BACKTICK = "`"
SUBSTITUTION = "$("
EXPANSION = "${"
# Delar av ett ord som får ha blanksteg och `#` i sig, med sitt slut. `$[…]` är äldre aritmetik.
EXPANSIONER = {EXPANSION: "}", "$[": "]"}
# Skalets processnummer. Det andra `$` börjar ingen substitution.
PROCESSNUMMER = "$$"
# `${ …; }` och `${| …; }` kör ett kommando i nya versioner av skalen, till skillnad från `${x}`.
EXPANSION_MED_KOMMANDO = re.compile(r"\$\{[\s|]")
# `:-`, `-`, `:=`, `=`, `:+`, `+`, `:?` eller `?` efter namnet, som i `${x:-värde}`.
EXPANSION_MED_VARDE = re.compile(r"\$\{[#!]?(?:\w+|[@*#?$!-])(?:\[[^]]*\])?:?[-=+?]")
# `$'…'`, där omvänt snedstreck skyddar ett citattecken.
ANSI_CITAT = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.DOTALL)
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
    där orden är värden och inte kommandon. `i_citat` är sant inom dubbla citattecken,
    `i_monster` där ett mönster i `case` står och `i_villkor` mellan `[[` och `]]`.
    """

    slut: str = ""
    ar_lista: bool = False
    i_citat: bool = False
    tecken: list[str] = field(default_factory=list)
    har_ord: bool = False
    kommando: Kommando = field(default_factory=Kommando)
    vantar_pa_mal: str | None = None
    djup: int = 0
    oppna_case: int = 0
    i_monster: bool = False
    i_villkor: bool = False

    def glom_ordet(self) -> None:
        self.tecken, self.har_ord = [], False

    def saknat_slut(self) -> str:
        """Det som skulle ha avslutat något som fortfarande är öppet, eller en tom sträng."""
        oppna = {
            self.slut: self.slut != "",
            "]]": self.i_villkor,
            "esac": self.oppna_case > 0,
            ")": self.djup > 0 or self.slut == ")",
        }
        return next((slut for slut, ar_oppet in oppna.items() if ar_oppet), "")


class Tolk:
    """Delar en kommandorad i kommandon och ord, ungefär som skalet gör.

    Ett kommando inne i `$(…)`, `<(…)` eller backtick blir ett eget kommando, också inom dubbla
    citattecken. Inom enkla citattecken är allt text, och en kommentar med `#` hoppas över fram
    till radbrytningen. Texten i en heredoc hör till kommandot som läser den. Skalet kör `$(…)`
    och backtick i den om avgränsaren saknar citattecken. `${…}` är en del av ordet, också med
    blanksteg och `#` i. Ett citattecken eller en klammer som inte stängs ger `ValueError`.
    `las_till_slutet` läser texten till `kommandon` och `omdirigeringar`.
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
        self.avsluta_kommando()
        if self.niva.saknat_slut():
            raise ValueError(f"{self.niva.saknat_slut()} saknas")

    def ar_vid_slutet(self) -> bool:
        """Sant på nivåns slut, men inte i en parentes, ett mönster eller ett villkor i den."""
        ar_inne_i_nagot = self.niva.djup != 0 or self.niva.i_monster or self.niva.i_villkor
        return not ar_inne_i_nagot and self.aktuellt_tecken() == self.niva.slut

    def las_tecken(self) -> None:
        tecken = self.aktuellt_tecken()
        if self.niva.i_villkor:
            self.las_villkorstecken(tecken)
        elif tecken == "#" and self.borjar_kommentar():
            self.las_kommentar()
        elif self.niva.i_monster:
            self.las_monstertecken(tecken)
        else:
            self.las_kommandotecken(tecken)

    def las_kommandotecken(self, tecken: str) -> None:
        if tecken in MELLANRUM:
            self.avsluta_ord()
            self.pos += 1
        elif tecken in OPERATORTECKEN:
            self.las_operator(tecken)
        elif tecken in PARENTESER:
            self.las_parentes(tecken)
        else:
            self.las_ordtecken(tecken)

    def borjar_kommentar(self) -> bool:
        """Sant om `#` står först i ett ord. Efter `(` kan det vara ett mönster i zsh, `(#i)a*`."""
        return not self.niva.har_ord and not self.text.endswith("(", 0, self.pos)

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
        elif self.text.startswith("$'", self.pos):
            self.las_ansi_citat()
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
            self.borja_case_eller_villkor(ordet)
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
        inre.niva.i_citat = True
        while inre.aktuellt_tecken():
            inre.las_tecken_i_dubbelt_citat()
        self.kommandon += inre.kommandon
        self.omdirigeringar += inre.omdirigeringar

    # --- Parenteser, arrayer, aritmetik och case ---

    def las_parentes(self, tecken: str) -> None:
        if ARRAY.fullmatch("".join(self.niva.tecken)) and tecken == "(":
            self.las_inre("(", ")", ar_lista=True)
            return
        if not self.niva.har_ord and self.las_aritmetik(self.pos):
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
        slut = self.parentesparen.get(borjan + 1)
        return slut if slut is not None and self.text.startswith("))", slut) else None

    @cached_property
    def parentesparen(self) -> dict[int, int]:
        """Platsen för varje `(` och dess `)`. Räknas en gång, så att tiden växer linjärt."""
        paren: dict[int, int] = {}
        oppna: list[int] = []
        for parentes in PARENTES.finditer(self.text):
            if parentes.group() == "(":
                oppna.append(parentes.start())
            elif oppna:
                paren[oppna.pop()] = parentes.start()
        return paren

    def borja_case_eller_villkor(self, ordet: str) -> None:
        """Efter `case <ord> in` följer ett mönster, och efter `[[` ett villkor, inga kommandon."""
        if self.niva.ar_lista or ordet not in ("in", "[["):
            return
        ord_ = efter_skalorden(self.niva.kommando.ord_)
        if ord_ == ["[["]:
            self.niva.i_villkor = True
        elif ord_[:1] == ["case"] and len(ord_) == 3:
            self.niva.kommando = Kommando()
            self.niva.oppna_case += 1
            self.niva.i_monster = True

    def las_villkorstecken(self, tecken: str) -> None:
        """Läser i `[[ … ]]`, där bara `$(…)`, `<(…)` och backtick är kommandon."""
        if self.text.startswith(PROCESSUBSTITUTION, self.pos):
            self.las_inre(PROCESSUBSTITUTION, ")")
        elif tecken == "\n":
            self.avsluta_ord()
            self.las_radbrytning()
        elif tecken in VILLKORETS_SKILJETECKEN:
            self.avsluta_ord()
            self.pos += 1
        elif not self.niva.har_ord and VILLKORETS_SLUT.match(self.text, self.pos):
            self.niva.i_villkor = False
            self.lagg_till("]]")
            self.pos += len("]]")
        else:
            self.las_ordtecken(tecken)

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

    def las_ansi_citat(self) -> None:
        citat = ANSI_CITAT.match(self.text, self.pos)
        if citat is None:
            raise ValueError("' saknas")
        self.lagg_till(citat.group(1))
        self.pos = citat.end()

    def las_dubbelt_citat(self) -> None:
        self.pos += 1
        self.niva.har_ord = True
        utanfor, self.niva.i_citat = self.niva.i_citat, True
        while self.aktuellt_tecken() != '"':
            self.las_tecken_i_dubbelt_citat()
        self.niva.i_citat = utanfor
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
        borjan = (BACKTICK, SUBSTITUTION, PROCESSNUMMER, *EXPANSIONER)
        return self.text.startswith(borjan, self.pos)

    def las_substitution(self) -> None:
        """Läser `$(…)` och backtick som egna kommandon, och `${…}` som en del av ordet."""
        if self.aktuellt_tecken() == BACKTICK:
            self.las_inre(BACKTICK, BACKTICK)
        elif EXPANSION_MED_KOMMANDO.match(self.text, self.pos):
            self.las_inre(EXPANSION, EXPANSIONER[EXPANSION])
        elif self.text.startswith(tuple(EXPANSIONER), self.pos):
            self.las_expansion()
        elif self.text.startswith(PROCESSNUMMER, self.pos):
            self.lagg_till(PROCESSNUMMER)
            self.pos += len(PROCESSNUMMER)
        elif not self.las_aritmetik(self.pos + 1):
            self.las_inre(SUBSTITUTION, ")")

    def las_expansion(self) -> None:
        """Läser `${…}` eller `$[…]` till sitt slut. Bara `$(…)` och backtick i den är kommandon.

        I `"${x:-it's}"` är det enkla citattecknet text. I `"${x#'}'}"` skyddar det tecknen.
        """
        med_varde = EXPANSION_MED_VARDE.match(self.text, self.pos) is not None
        apostrof_ar_text = self.niva.i_citat and med_varde
        oppning = self.text[self.pos : self.pos + 2]
        slut = EXPANSIONER[oppning]
        self.lagg_till(oppning)
        self.pos += len(oppning)
        while self.aktuellt_tecken() != slut:
            self.las_tecken_i_expansion(apostrof_ar_text)
        self.lagg_till(slut)
        self.pos += 1

    def las_tecken_i_expansion(self, apostrof_ar_text: bool) -> None:
        tecken = self.aktuellt_tecken()
        if not tecken:
            raise ValueError("} eller ] saknas")
        if tecken == "'" and apostrof_ar_text:
            self.lagg_till(tecken)
            self.pos += 1
        else:
            self.las_ordtecken(tecken)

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


def efter_skalorden(ord_: list[str]) -> list[str]:
    """Orden där `[[` och `case` är reserverade ord om de står först.

    Efter ett omslag eller en tilldelning är de vanliga argument, som i `env [[ a; git push`.
    Skalordet `time` har bara flaggan `-p`.
    """
    while ord_:
        if ord_[0] == "function" or ord_[:2] == ["time", "-p"]:
            ord_ = ord_[2:]
        elif ord_[0] in SKALORD or ord_[0] == "time":
            ord_ = ord_[1:]
        else:
            return ord_
    return []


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
