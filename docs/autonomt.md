# Autonoma agentsessioner

En autonom session arbetar från uppgift till öppen PR utan att ägaren godkänner varje steg.
Den körs i en sandlåda (nono, bara macOS) och arbetar som projektets GitHub-app. Beslutet och
skälen står i `specs/001-arbetssatt/research/R6-autonoma-sessioner.md`, reglerna i
constitution (Arbetsflöde och kvalitetsgrindar).

I exemplen nedan är `<namn>` projektets namn i `agent/projekt.json`, till exempel
`musiksorterare`, och `<org>/<repo>` dess repo.

## Vad en session kan och inte kan

| | |
|---|---|
| Skriva | sin worktree, sessionens egen katalog (ny för varje session) och gits data: `objects/`, `refs/`, `logs/` och den egna worktreens gitdata (inte andra worktrees) |
| Läsa men inte skriva | kärnan (`.claude/`, `.github/`, `agent/`, `.mcp.json`, constitution, Spec Kits tillägg (`.specify/extensions.yml` och `.specify/extensions/`), `Makefile`, skyddsskripten i `scripts/` och skripten där som CI kör), projektets skyddade filer och kataloger i `agent/projekt.json` och allt annat i huvudrepots `.git`: `config`, `hooks`, `commondir`, worktreens `.git` och pekarfilerna för alla worktrees |
| Inte flytta, byta ut eller ta bort | katalogerna ovanför det skyddade, till exempel `.specify/`, `config/`, `scripts/` och worktreens rot. Oskyddade filer i dem går att skriva. Saknas en sådan katalog kan sessionen inte skapa den. För `specs/` och specarnas kataloger gäller regeln i hooken (se *Det hooken nekar*) |
| Inte skapa | ett eget repo (`.git`) någonstans under worktreen |
| Inte nå | `~/.aws`, `~/.ssh`, ägarens `~/.claude`, nyckelringen, 1Password, Orca, inställningsfilen och sessionens profil |
| Nätverk | Anthropic, GitHub och projektets värdar i `agent/projekt.json`. Allt annat nekas |
| GitHub | läsa allt publikt, pusha grenar, skapa och ändra PR:er och issues i projektets repo, kommentera och sätta etiketter. Inte merga, inte ändra arbetsflöden eller rulesets |
| Hooken nekar | förstörande kommandon, skrivning till skyddade filer, andra MCP-verktyg än CodeScenes granskning och, efter 30 minuter, allt utom överlämningen (se *Det hooken nekar*) |
| Sluta | bara när `make check` är grön, efter en fråga till ägaren eller när tiden är slut (se *Så slutar en session*) |
| Tid | efter 30 minuter bara överlämning, efter 35 minuter stoppas sessionen |

Sessionen ser aldrig appens nyckel, appens token eller Claude-inloggningen. Nonos proxy
lägger på dem utanför sandlådan.

## Sätta upp sandlådan för ett projekt (en gång per projekt)

1. **GitHub-appen**: skapa en app i organisationen, till exempel `<namn>-agent`, med
   rättigheterna *Contents*, *Pull requests* och *Issues* (läsa och skriva) och *Metadata*
   (läsa). Installera den bara på projektets repo. Skapa en privat nyckel och lägg den i
   agentens valv i 1Password.
2. **`agent/projekt.json`** (`scripts/agentprojekt.py` beskriver fälten):

   ```json
   {
     "namn": "musiksorterare",
     "repo": "Zappiamo-AB/musiksorterare",
     "app": {
       "namn": "musiksorterare-agent",
       "app_id": "<appens id>",
       "installation_id": "<installationens id>",
       "anvandar_id": "<botens användar-id>"
     },
     "skyddat": {"filer": ["go.mod", "go.sum"], "kataloger": ["infra"]},
     "natverk": {"vardar": ["proxy.golang.org", "sum.golang.org", "pypi.org", "files.pythonhosted.org"]},
     "nono": {"bas": "go-dev", "grupper": []}
   }
   ```

   - `anvandar_id` är botens användar-id: `gh api /users/<appens namn>%5Bbot%5D --jq .id`.
     Det ger commitadressen `<id>+<app>[bot]@users.noreply.github.com`.
   - `skyddat`: det projektet inte vill att en session ändrar på egen hand, till exempel
     beroendena (`go.mod`, `Cargo.toml`, `pyproject.toml`, `uv.lock`), verktygens
     konfiguration, domänregler och infrastrukturen. Skript i `scripts/` som bara projektets
     egna arbetsflöden kör ska stå här (beslut R6 punkt 2), och ett prov fäller om de saknas.
   - `natverk.vardar`: språkets paketregister. `pypi.org` och `files.pythonhosted.org`
     behövs för arbetssättets prov (`uv run … pytest`).
   - `nono`: basprofilen för språket. `nono profile list` visar vilka som finns.
3. **Repo-variabeln `AGENT_APP`** med appens namn, så att agentgranskningen granskar appens
   PR:er (`.github/workflows/agentgranskning.yml`).
4. **Rulesetet `main`** kräver också kontrollen *Ägarens godkännande*
   (`.github/workflows/agarens-godkannande.yml`). Appen har skrivrätt för att kunna pusha,
   och med den går det att merga. Kontrollen är röd på en PR som appen har skapat eller
   pushat till, tills en administratör har godkänt den senaste commiten. Står en administratör
   som författare och appen har pushat, säger kontrollen att PR:en ska stängas och att appen ska
   öppna en ny från samma gren, eftersom GitHub inte låter författaren godkänna sin egen PR.
5. **1Password**: ett valv för agenten med appens nyckel och en Claude-token
   (`claude setup-token`), och ett tjänstekonto som bara har läsrätt till det valvet. Lägg
   tjänstekontots token i ett annat valv, så att tjänstekontot inte kan läsa sin egen token.

## Installera på datorn (en gång per dator och projekt)

1. Verktyg: `brew install nono 1password-cli python@<v>`, där `<v>` är `3.NN` ur
   `.python-version` (R1). Starten, hookarna och proxyn kör skripten med
   `/opt/homebrew/bin/python<v> -E -s` och avbryter om den saknas, eller om filen saknas eller
   inte har formatet `3.NN` eller `3.NN.N`. Sökvägen
   är Homebrews på en Mac med Apple-chip, så den autonoma sessionen kräver en sådan. Sandlådan
   får inte skriva under `/opt/homebrew`. Rollernas hookar och `fraga` kör däremot `python3`
   först i PATH, som sandlådan ärver från starten. Den ska också ha minst versionen i `.python-version` (R1).
   `python@<v>` lägger inget `python3` i `/opt/homebrew/bin`, bara i
   `/opt/homebrew/opt/python@<v>/libexec/bin`. I 1Password-appen: Inställningar → Utvecklare →
   *Integrera med 1Password CLI*. nono ska vara minst den version som står i `LAGSTA_NONO`
   i `agent/start.sh`. Starten stannar med en äldre, se *Starta en session*.
2. Klonen med reglerna. Den ligger utanför alla worktrees, och ingen sandlåda kan skriva i den:

   ```sh
   git clone https://github.com/<org>/<repo>.git ~/.local/share/<namn>-agent/regler
   ```

3. Stäng av repon utan `.git` i gits egna inställningar. En session kan inte skapa ett eget
   repo med `.git` i worktreen, men en katalog med bara `HEAD`, `objects/` och `refs/` går
   inte att förbjuda. Git läser en sådan bara om det körs i just den katalogen, och den här
   inställningen stänger även det. Starten vägrar när den saknas:

   ```sh
   git config --global safe.bareRepository explicit
   ```

4. Inställningsfilen `~/.config/<namn>-agent/installningar` med platserna i 1Password.
   Inga hemligheter står i filen, och den ligger inte i repot:

   ```
   AGENT_NYCKEL=op://<valv>/<objekt>/private key
   AGENT_CLAUDE_TOKEN=op://<valv>/<objekt>/credential
   AGENT_CODESCENE_TOKEN=
   AGENT_TJANSTEKONTO=op://<ett annat valv>/<objektets id>/credential
   ```

   - `AGENT_NYCKEL`: GitHub-appens privata nyckel.
   - `AGENT_CLAUDE_TOKEN`: en token från `claude setup-token`.
   - `AGENT_CODESCENE_TOKEN`: lämnas tom. CodeScene-MCP:n fungerar inte i sandlådan (se
     *Kända begränsningar*), och en token här syns i sandlådans miljö utan att göra nytta.
   - `AGENT_TJANSTEKONTO`: token för tjänstekontot. Utan raden läser nono och proxyn genom
     1Password-appen under hela sessionen, och appens inloggning når då hela ditt
     1Password. 1Password döper objektet till *Service Account Auth Token: <namn>*, och ett
     kolon får inte stå i en `op://`-plats. Använd därför objektets id, som
     `op item list --vault "<valvet>"` visar.

## Starta en session

Kör alltid skriptet i klonen, aldrig kopian i en worktree:

```sh
~/.local/share/<namn>-agent/regler/agent/start.sh <worktree> "<uppgiften>"
```

Det som står efter worktreen skickas vidare till `claude`, till exempel `-p "<uppgiften>"`
för en körning utan dialog. Modellen är Claude Codes förval. Välj en annan med `--model`.

Från Orca, så att sessionen syns som en terminal i worktreen:

```sh
orca terminal create --worktree path:<worktree> \
  --command "$HOME/.local/share/<namn>-agent/regler/agent/start.sh <worktree>"
```

**Utan Touch ID**, för en loop som du själv har satt upp och övervakar:

```sh
# En gång, och efter varje byte av token: lägg token i en egen nyckelring.
# Kommandot går på standard in till `security -i`, så token syns inte på kommandoraden eller i
# historiken. Använd inte `-w` med fråga: den kapar värdet på 128 tecken, och token är längre.
NYCKELRING=~/Library/Keychains/<namn>-agent.keychain-db
# Bara första gången, eller på en ny dator: skapa nyckelringen med ett nytt lösenord, spara
# lösenordet i 1Password, och låt den låsa sig efter 10 timmar och när datorn vilar.
security create-keychain "$NYCKELRING"
security set-keychain-settings -l -u -t 36000 "$NYCKELRING"
# Varje gång token byts:
security unlock-keychain "$NYCKELRING"
{ printf 'add-generic-password -U -a %s -s <namn>-tjanstekonto -w ' "$USER"
  op read -n "op://<valvet med tjänstekontots token>/<objektets id>/credential"
  printf ' %s\n' "$NYCKELRING"; } | security -i
# Kontrollera längden (cirka 850 tecken, inte 128):
security find-generic-password -a "$USER" -s <namn>-tjanstekonto -w "$NYCKELRING" | tr -d '\n' | wc -c

# Varje start:
AGENT_TJANSTEKONTO_TOKEN="$(security find-generic-password -a "$USER" -s <namn>-tjanstekonto -w "$NYCKELRING")" \
  ~/.local/share/<namn>-agent/regler/agent/start.sh --tjanstekonto-ur-miljon <worktree> -p "<uppgiften>"
```

Token ska komma från något som inte frågar efter Touch ID, till exempel nyckelringen som
här. Läser du den med `op read` genom 1Password-appen får du frågan ändå, och appens
inloggning, som når hela ditt 1Password, är då öppen tills starten har avslutat den.

Variabeln sätts bara för det kommandot. Exportera den aldrig i skalprofilen: då ärvs den av
allt du startar i terminalen, också vanliga Claude Code-sessioner utanför sandlådan, och
token gäller tills den roteras. Utan flaggan används variabeln inte. Med flaggan går en
session att starta obevakat, och starten syns inte i 1Password som ditt godkännande.

Starten gör det här, i ordning:

1. Läser projektets namn och repo i `agent/projekt.json`, hämtar `main` från GitHub till
   klonen och startar om sig själv därifrån. Går hämtningen inte, startas ingen session.
   Sedan kontrollerar den versionen av nono (se nedan).
2. Skapar en ny katalog för sessionen i `~/.local/share/<namn>-agent/hem/` och skriver
   sessionens git-konfiguration, med appens bot som författare, bredvid loggen. Saknas appen
   i `agent/projekt.json` startas ingen session. Starten skriver aldrig där en session kan
   skriva.
3. Skapar sessionens nono-profil med `scripts/agentprofil.py`.
4. Läser tjänstekontots token genom 1Password-appen (Touch ID) och avslutar appens
   inloggning med `op signout --all`, så att inget konto är inloggat när flera är det. Token
   ges bara till nono och proxyn, aldrig till sandlådan. Inloggningar till 1Password i din
   miljö (`OP_SERVICE_ACCOUNT_TOKEN`, `OP_CONNECT_*`, `OP_SESSION_*`) tas bort redan innan
   sessionens katalog skapas, före första läsningen.
5. Startar en vakt som stoppar sessionen efter 35 minuter.
6. Kör `agent/i_sandladan.sh` i sandlådan. Det svarar i förväg på Claude Codes
   välkomstdialog och på frågan om mappen är betrodd, för både worktreen och huvudklonen
   (`scripts/agentskydd.py betrodda`), och startar Claude Code i auto-läget utan
   MCP-servrar. Det kopplar också in hookarna från klonen med `--settings`:
   `scripts/agentskydd.py` prövar varje verktygsanrop, och `scripts/agentstopp.py` körs när
   sessionen vill sluta. Sessionens egna användarinställningar läses inte
   (`--setting-sources project`), så en session kan inte stänga av hooken genom att skriva
   en `settings.json`. Går inställningarna inte att skapa, startar ingen session.
   Konfigurationen och cacharna ligger i sessionens egen katalog, så inställningar, hooks,
   minne och paket följer inte med från en annan session.

**Versionen av nono**: den lägsta och den prövade versionen står som konstanterna
`LAGSTA_NONO` och `PROVADE_NONO` i `agent/start.sh`.

- **Äldre än den lägsta**: starten stannar med ett fel som namnger båda versionerna, innan
  något skapas. Uppgradera med `brew upgrade nono` och starta igen.
- **Nyare än den prövade**: starten skriver en varning och startar sessionen. Skydden i
  sandlådan bygger på nonos regler, så pröva dem med den nya versionen innan sessionen får
  arbeta obevakat: låt den försöka skriva en skyddad fil, till exempel `Makefile`, och nå en
  värd utanför listan, och läs `nono.log` och revisionsspåret. Håller skydden, höj
  `PROVADE_NONO` i en vanlig PR. Håller de inte, stoppa sessionen med `nono stop <namn>` och
  gå tillbaka till den prövade versionen.

## Det hooken nekar

`scripts/agentskydd.py` körs före varje verktygsanrop och svarar med ett skäl när det nekar.
Hooken är ett skyddsräcke som ger ett tydligt besked. Gränserna är sandlådan och GitHub.

| Regel | Nekas | Gör i stället |
|---|---|---|
| Förstörande git | `git reset --hard`, `git clean`, `git push --force` (också `-f`, `--force-with-lease` och `+gren`), `git push --delete` och `:gren`, `git branch -D`, `git stash` utom `list` och `show` | en ny commit, `git revert`, `git branch -d` |
| Radering | `rm -r` med ett mål utanför worktreen, worktreen själv eller en variabel i sökvägen. `find` med `-delete` eller `-exec` som börjar i worktreens rot, utanför worktreen eller i en katalog med skyddade filer, `find -execdir` med till exempel `rm`, och `find` med mer än ett `-exec` | sökvägar inne i worktreen, och `find src …` eller `find tests …` |
| GitHub | `gh pr merge`, alla färdiga `gh`-kommandon, `gh api` mot rulesets, hemligheter, merge och GraphQL | recepten med `gh api` nedan |
| Betrodd text (R9) | `gh api`, `curl`, `wget` och `WebFetch` som läser issues, PR:er, kommentarer eller granskningar, `gh api` som skriver dit utan `--silent` eller `--jq`, och kommandon med `gh` som inte går att tolka, till exempel en variabel i ändpunkten | `python3 scripts/betrodd_text.py issue\|pr <nr>`, och recepten nedan |
| Utanför sessionen | `orca`, `op`, `aws`, `claude`, `nono`, `cdk` utom `synth`, `ls` och `doctor` | stanna och fråga ägaren |
| Beroenden | `uv add`, `uv remove`, `npm install <paket>`, `npm uninstall` och npm:s alias för dem | stanna och fråga ägaren |
| Skyddade filer | skrivning med filverktygen, `>`, `tee`, `sed -i`, `cp` och `ln` till filen, `mv`, `rm`, `git checkout` med flera till `specs/*/spec.md`, constitution, `.specify/extensions.yml`, `.specify/extensions/`, `.github/`, `.claude/`, `agent/`, `.mcp.json`, skyddsskripten (`scripts/agent*.py`, `scripts/subagentskydd.py`, `scripts/omradesskydd.py`, `scripts/kommandotolk.py`), listan och skripten för betrodd text (`config/betrodda.toml`, `scripts/betrodd*.py`), skripten som CI kör (`scripts/agarens_godkannande.py`, `scripts/granskarens_kommandon.py`, `scripts/konflikter.py`, `scripts/kontrollera_main.py`, `scripts/publicera_granskning.py`, `scripts/uppgifter.py`), `Makefile` och projektets skyddade filer och kataloger i `agent/projekt.json` | stanna och fråga ägaren |
| Kataloger ovanför skyddade filer | `mv`, `rm`, `git mv` och `git rm` på till exempel `.specify/`, `config/`, `scripts/` eller `specs/<spec>/`, och `mv`, `cp`, `ln`, `install` och `git mv` som lägger något med en sådan katalogs namn på dess plats. `cp` av innehållet i en katalog (`src/.`, `src/`) till en sådan katalog. `git checkout`, `git restore` och `git reset` som hämtar den från en annan version än `HEAD`, till exempel `git checkout main -- config` | flytta eller ta bort enskilda filer, eller stanna och fråga ägaren |
| Inställningen | allt, om `agent/projekt.json` inte går att läsa | rätta inställningen i en vanlig PR |
| MCP | alla MCP-verktyg utom CodeScenes fem granskningsverktyg | – |
| Efter 30 minuter | allt utom `git add`, `git commit`, `git push`, `git status`, `gh api` och kommandot `fraga` | lämna över: pusha och öppna ett utkast till PR som säger vad som återstår |

Hooken nekar också ett kommando som den inte kan tolka, till exempel med ett oavslutat
citattecken. Skriv då kommandot enklare. Ett ord från `find` (`-exec`, `-delete`, `-fprint`
med flera) i ett kommando som inte är `find` nekas också, till exempel
`grep -n -- -exec fil`: sök då med ett mönster som `[-]exec`. Den prövar varje del av ett
sammansatt kommando, också det som står i `bash -c "..."`, `$(...)` och efter `env`, `sudo`
eller `xargs`. En relativ sökväg prövas från anropets katalog och från varje katalog som ett
`cd` tidigare i samma kommando kan ha lett till, och efter `git -C`. Ett `cd` på översta
nivån, utan parentes och variabler framför, som följs av `&&` flyttar katalogen för resten av
kedjan med `&&`, eftersom resten bara körs när `cd` lyckades. Katalogen efter `cd` räknas
både som bash gör, där `l/..` tas bort som text, och genom länkarna, och sökvägen prövas från
båda. Efter `;`, `||`, `|` eller en parentes kan resten stå i katalogen före `cd`, och då
prövas sökvägen därifrån också. `cd -`, `popd` och `cd` till en variabel eller ett jokertecken
nekas, eftersom hooken inte kan följa dem. `cp` och `ln` nekas bara när målet, eller källans
namn i målet när det är en katalog, är skyddat eller har något skyddat under sig. För `mv`
prövas också källan. En överkatalog som finns får vara målet, så `mv src/a.py scripts/` går. Med
en flagga som gör målet till källans nya namn (`-T` och `--no-target-directory`, `-h` för `mv`
och `ln`, `-n`, `-F` och `--no-dereference` för `ln`) får den inte vara det: skriv `ln -s
../src/a.md docs/` utan `-n`. En skyddad fil får vara källan för `cp` och `ln`. Med en flagga
som tar ett värde (`-t`, `-S`) prövas alla argument, och värdet i flaggan
(`--target-directory=dist`). Orden efter `< fil` hör till kommandot och prövas också.

En sökväg med jokertecken (`*`, `?`, `[…]`) eller klamrar (`{a,b}`) jämförs med det skyddade som
mönster, oavsett vad som finns på disken. `*` träffar också namn som börjar med punkt, och ett
intervall (`{a..z}`) räknas som `*`. `rm src/*.pyc` och `cp src/*.md docs/` går, men inte `rm -r
docs/*` eller `mv src/texter/* docs/`. `cp -r src/. dist/` går, men inte till en katalog ovanför
det skyddade. I git går jokertecknen också över `/`. En sökväg till de git-kommandon som skriver
filer (`checkout`, `restore`, `apply`, `rm`, `mv` och `reset` från en annan version) nekas om
den börjar med `:` eller innehåller bakstreck. Skriv sökvägar från indexet efter `--`, till
exempel `git reset -- src docs`, för utan `--` läses det första ordet som en version. Det som
inte går att pröva nekas: `..` efter ett led med jokertecken, ett ord följt av en parentes, fler
än 64 alternativ i ett ord och ett kommando som tar mer än fem sekunder att pröva. Skriv då
filerna med namn. `git rm` med `--pathspec-from-file` nekas också, eftersom sökvägarna inte står
i kommandot.

`install` prövas som `cp`, men en skyddad fil får inte vara källan. Med `-d` är alla argument
kataloger som skapas, och då prövas bara om de är skyddade.

Ändra reglerna i `scripts/agentskydd.py` med testerna i `tests/unit/test_agentskydd.py`, i en
vanlig PR. De gäller när ägaren har mergat. Katalogerna ovanför det skyddade har sina tester i
`tests/unit/test_overkataloger.py` och, i en riktig sandlåda, i
`tests/unit/test_overkataloger_i_sandladan.py`. Kör den senare lokalt på en Mac med nono. Den
hoppas över i CI och i en autonom session, eftersom nono inte startar inne i nono (prövat med
0.84.0). Jokertecknen och skrivsätten har sina i `tests/unit/test_jokertecken.py`,
`tests/unit/test_skrivsatt_i_kommandon.py` och `tests/unit/test_provningens_granser.py`.
Stop-hooken har sina tester i
`tests/unit/test_agentstopp.py` och revisionsspåret i `tests/unit/test_agentsession.py`.

## Så slutar en session

När sessionen vill sluta kör Stop-hooken (`scripts/agentstopp.py`) `make check` i worktreen.
Sessionen får sluta på ett av tre sätt:

1. **Grön**: `make check` går igenom.
2. **Fråga till ägaren**: sessionen har kört kommandot nedan. Då körs inte `make check`.
3. **Tiden är slut**: 30 minuter har gått. En `make check` som pågår då avbryts med SIGTERM,
   och det som lever kvar efter högst 3 sekunder med SIGKILL.

Är `make check` röd får sessionen beskedet "Stoppat av agentskyddet: make check är röd" med
slutet av utskriften, och fortsätter.

**För agenten**: installera projektets beroenden innan du kör `make check` första gången, med
de kommandon som `CLAUDE.md` anger för projektet. En ny worktree har inga installerade
beroenden, och cacharna börjar tomma i varje session.

**För agenten**: när du inte kommer vidare utan ägaren (en skyddad fil, en otydlig spec, ett
nytt beroende, något som kostar pengar eller rör molnet, eller ett acceptanstest som måste
ändras), ställ frågan så här:

```sh
python3 scripts/agentskydd.py fraga '<frågan>'
```

Skriv kommandot precis så, från worktreens rot: utan `uv run`, variabler eller flaggor till
`python3`, annars känner hooken inte igen det. Frågan står i enkla citattecken och utan
backtick, eftersom skalet annars kör det som står mellan dem. Pusha sedan det som är gjort,
öppna ett utkast till PR med frågan överst i beskrivningen och avsluta med frågan som ditt
sista svar. Kommandot fungerar också efter 30 minuter.

## Revisionsspåret

Hookarna skriver en rad JSON per beslut i
`~/.local/share/<namn>-agent/hem/<session>/revisionsspar.jsonl`:

```json
{"tid": "2026-12-13T13:55:01+00:00", "session": "…", "verktyg": "Bash", "beslut": "nekat", "regel": "git clean tar bort filer som inte går att få tillbaka", "anrop": "git clean -n", "fraga": "", "subagent": "agent-7f3c", "subagenttyp": "implementerare"}
```

`regel` är skälet när anropet nekades. `anrop` är kommandot eller filen, högst 500 tecken.
`subagent` och `subagenttyp` är subagentens id och typ, när Claude Code skickar dem i
hookens indata (`agent_id` och `agent_type`). En rad utan dem kommer från huvudsessionen.
Stop-hookens rader har verktyget `Stop` och regeln `make check är grön`, `make check är röd`,
`fråga till ägaren` eller `tiden är slut`. Nekade anrop och frågor hittas så här:

```sh
grep -h '"nekat"' ~/.local/share/<namn>-agent/hem/<session>/revisionsspar.jsonl
grep -h -v '"fraga": ""' ~/.local/share/<namn>-agent/hem/<session>/revisionsspar.jsonl
```

Går en rad inte att skriva nekas anropet. Filen ligger i sessionens egen katalog, eftersom
hookarna körs i sandlådan, så en session kan själv skriva i den. Den är underlag för att
justera reglerna, inte ett bevis. Nonos logg skrivs utanför sandlådan.

## Vem som svarar

Startas sessionen av en huvudagent svarar huvudagenten på frågorna, utom frågor om
säkerhet, krav, arbetssättet och avvikelser från constitution, som går till ägaren
(skillen `autonom-session`). Svaret kommer i en ny start på samma gren, med frågan och
svaret i uppgiften. Dialogen står i PR:ens avsnitt *Dialog med den autonoma sessionen*.

**För agenten**: ställ frågan på samma sätt vem som än svarar. Öppna alltid PR:en själv, som
utkast, också när `make check` är grön. Då står appen som författare, och ägaren kan godkänna
PR:en. Förgranskningen görs efter att du har slutat, och
sedan markeras PR:en som klar utanför sandlådan.

## För agenten: GitHub i en autonom session

`gh pr create`, `gh pr view`, `gh pr checks` och de andra färdiga kommandona fungerar inte.
De använder GraphQL, som är stängt, eftersom en merge inte går att skilja från en läsning där.
Använd `gh api`, och skriv ut `<org>/<repo>` (`agent/projekt.json`) i varje kommando. Hooken nekar
en variabel i ändpunkten. Skriv texten inom enkla citattecken. Den får ha flera rader, men inte
ett enkelt citattecken:

```sh
git push origin HEAD                                            # grenen (git push utan argument fungerar inte)
# öppna PR som utkast, svaret är PR:ens nummer
gh api -X POST repos/<org>/<repo>/pulls -f title='…' -f head=<gren> -f base=main -F draft=true -f body='…' --jq .number
# ändra beskrivningen
gh api -X PATCH repos/<org>/<repo>/pulls/<nr> -f body='…' --silent
# kommentera
gh api -X POST repos/<org>/<repo>/issues/<nr>/comments -f body='…' --silent
# CI
gh api repos/<org>/<repo>/commits/<sha>/check-runs --jq '.check_runs[] | "\(.name): \(.conclusion)"'
# läsa issuen, och PR:en med kommentarerna och granskningen
python3 scripts/betrodd_text.py issue <nr>
python3 scripts/betrodd_text.py pr <nr>
```

Skrivningarna har `--silent` eller `--jq`, eftersom GitHub annars svarar med hela objektet, där
text från andra kan stå (beslut R9). `betrodd_text.py kort` och `status` använder GraphQL och
fungerar inte här. Korten flyttas utanför sandlådan.

Ett anrop som inte är tillåtet får svaret 401 *Bad credentials*. Det betyder att proxyn inte
lade på någon token, inte att inloggningen är trasig. Försök inte gå runt det.

Utgå från aktuell `main`. Om `.github/workflows/agentgranskning.yml` har ändrats på `main`
sedan grenen skapades måste grenen uppdateras, annars blir PR:en inte granskad.

Ombasera inte själv (`git rebase`, `git merge origin/main`, `git pull`). Har `main` ändrat
en fil som är skrivskyddad i sandlådan stannar git halvvägs med `could not detach HEAD` och
lämnar worktreen med ändringar som inte är dina. Behöver grenen uppdateras: pusha det som är
gjort och fråga. Huvudagenten eller ägaren ombaserar utanför sandlådan.

## Felsökning

- **Loggen** för en session ligger i `~/.local/state/<namn>-agent/sessioner/<session>/nono.log`,
  tillsammans med profilen som användes. Sessionens historik i Claude Code, dess cachar och
  revisionsspåret ligger i `~/.local/share/<namn>-agent/hem/<session>/`. Katalogerna tas
  inte bort automatiskt och kan bli stora. Ta bort gamla för hand med `rm -rf <katalog>`,
  utan snedstreck sist, så att en länk inte följs.
- **"agent/projekt.json går inte att läsa"** eller **"Sessionens git-identitet saknas"**:
  rätta inställningen (se *Sätta upp sandlådan*). `python3 scripts/agentprojekt.py
  gitanvandare` visar felet.
- **"Not logged in · Please run /login"**: proxyn har ingen inloggning till Anthropic. Utan
  tjänstekonto: 1Password fick inget godkännande inom 30 sekunder. Med tjänstekonto: når
  det agentens valv, och är token roterad eller återkallad? Starta om och godkänn i
  1Password. `nono ps` visar körande sessioner och `nono stop <namn>` stoppar en.
- **"Kunde inte läsa tjänstekontots token"**: 1Password är låst, godkännandet uteblev eller
  platsen i `AGENT_TJANSTEKONTO` är fel.
- **"Kunde inte hämta main"**: datorn når inte GitHub. Ingen session startas, med avsikt.
- **503 från GitHub eller Anthropic i sandlådan**: proxyn fick ingen token. Är 1Password
  upplåst, och stämmer platserna i inställningsfilen?
- **"Nekat av agentskyddet: …"**: hooken nekade anropet, och skälet står efter kolonet. Är
  regeln fel, ändra den i `scripts/agentskydd.py` i en vanlig PR.
- **Varje anrop nekas med "starttid går inte att läsa" eller "revisionsspåret går inte att
  skriva"**: hookkommandot är trasigt eller sessionens katalog saknas. Hooken nekar hellre än
  släpper igenom. Starta en ny session.
- **Sessionen slutar inte**: `make check` är röd och Stop-hooken låter den fortsätta tills
  tiden är slut. Revisionsspåret visar varje försök som en rad med verktyget `Stop`.
- **Ett verktyg behöver en värd som nekas**: lägg till den i `natverk.vardar` i
  `agent/projekt.json` i en vanlig PR. Den gäller när ägaren har mergat.

## Kända begränsningar

- **End-to-end-tester i en webbläsare går inte i sandlådan.** En session kör `make check`
  och läser resultatet av end-to-end från CI.
- **Inga MCP-servrar.** Sessionen startas utan projektets `.mcp.json`.
- **CodeScene-MCP:n går inte i sandlådan.** Dess verktyg kontrollerar licensen utan att
  använda proxyn. En session kan inte köra `code_health_review` före commit och rättar
  kodhälsan efter kontrollen i CI.
- **Rollernas hooks kräver att huvudklonen är betrodd.** Claude Code räknar rollernas
  definitioner som komna från huvudklonen och hoppar över deras hooks, utan annat besked än
  i debugloggen, när den mappen inte är betrodd. Starten betror därför huvudklonen. Ändras
  hur Claude Code avgör var en definition kommer ifrån, slutar hookarna tyst att gälla.
  Pröva med `--debug-file` och raden *Registered … frontmatter hook(s)* efter en
  uppgradering.
- **Auto-lägets nekningar syns inte i revisionsspåret.** Klassificeraren i Claude Code
  bedömer anropet efter hooken. Det den nekar står bara i sessionens transkript, under
  `claude/projects/` i sessionens katalog.
- **Hooken ser bara anropet.** Ett skript som sessionen skriver och kör prövas inte, och
  inte heller en patch till `git apply`. Kärnan och projektets skyddade filer är också
  skrivskyddade i sandlådan, men specarna (`specs/*/spec.md`) är det inte, så en ändring
  den vägen stoppas först när ägaren läser PR:ens diff.
- **Stop-hooken kör worktreens `Makefile`.** `Makefile` är skrivskyddad, men en session som
  har ändrat testerna kan få `make check` grön ändå. Kontrollerna i CI och ägarens läsning av
  diffen är grinden.
- **Revisionsspåret är skrivbart för sessionen**, se *Revisionsspåret*.
- **En länk till en skyddad fil går att skriva genom** där sandlådan inte skrivskyddar
  filen. Hooken tillåter `ln` med en skyddad fil som källa, så `ln specs/001-x/spec.md x`
  följt av `echo y > x` ändrar specen. Det stoppas först när ägaren läser PR:ens diff.
- **Worktreen är inte en gräns mot ägaren.** Allt i den kan en session ha skrivit, också
  tester och installerade paket. Kör inte kod från en autonom sessions worktree utanför
  sandlådan förrän PR:en är granskad.
- **Appen kan merga en PR vars kontroller är gröna** om den kommer förbi sandlådan och
  kontrollen *Ägarens godkännande* saknas i rulesetet. Proxyn stoppar det, GitHub gör det
  inte utan kontrollen.
- **Cacharna börjar tomma i varje session.** Första körningen av språkets verktyg tar därför
  längre tid än i en vanlig session.
- **Bara i en egen worktree.** Starten vägrar i huvudutcheckningen, om worktreen har ett
  eget repo eller en undermodul, och om worktreen inte går att söka igenom eller dess index
  inte går att läsa.
- **Git kan inte ändra repots inställningar.** `git config` utan `--global`, `git remote add`
  och `git branch --set-upstream-to` nekas. Sessionens egna inställningar ligger i agentens
  katalog.
- **Bara macOS.** Skrivskydden bygger på Seatbelt-regler som nono inte kan uttrycka på Linux.
