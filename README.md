# Projektmall

Startpunkt för nya mjukvaruprojekt med specdriven agentisk utveckling (GitHub Spec Kit och Claude Code).
Mallen bygger på lärdomarna i Company Brain: [MASTER_LärdomarMjukvaruutveckling](https://docs.google.com/document/d/1SmPP_2eU5Xl-erwiWc1o_FhbxcZTeLIaLUnTp4sBvww/edit) (`Zappiamos Kunskapsbank/05_Rutiner_Playbooks`).
Nya lärdomar skrivs in där först och förs sedan in här.

## Innehåll

| Fil | Vad |
|-----|-----|
| `.specify/memory/constitution.md` | Mall-constitution. Följer med från mallen, återställs efter `specify init` och anpassas i `/speckit-constitution` |
| `CLAUDE.md` | Regler för agenten som gäller i alla projekt |
| `.python-version` | Den enda källan för Pythonversionen: golvet för arbetssättets skript och prov, och den fasta tolken i den autonoma sessionen (R1 punkt 4) |
| `.github/pull_request_template.md` | PR-mall med task-id, bevis per scenario och skärmbilder |
| `docs/uppstartschecklista.md` | Det som ska vara klart innan första spec och första merge |
| `docs/drift.md` | Mall för engångssteg och driftlogg |
| `docs/grindar.md` | Arkitekturgrinden, täckningsgrinden och kravmatrisens grind: inställningen, formaten, adaptrar per språk och Makefile |
| `docs/autonomt.md` | Autonoma sessioner: uppsättning, start, skydden, felsökning och kända begränsningar |
| `SECURITY.md` | Hur säkerhetshål i mallen rapporteras. Repot är publikt |
| `specs/001-arbetssatt/` | Startspec för arbetssättet: besluten om teknikstack, mallen, roller, granskning, parallella sessioner, autonoma sessioner och publika repon och språkoberoende grindar |
| `.claude/agents/` | Subagenterna `utforskare`, `testskrivare`, `implementerare`, `forgranskare` och `efterarbetare` |
| `.claude/skills/` | `granska-pr`, `kodhalsa`, `acceptanstester`, `lager-och-kontexter`, `autonom-session`, `boardkort` och `speckit-issuekrav-hamta` |
| `.specify/extensions.yml`, `.specify/extensions/` | Spec Kit-tillägget `issuekrav`: den obligatoriska hooken som hämtar kraven ur en issue före `/speckit-specify` (R3 punkt 8). Kommandots text är densamma som skillens, och `tests/unit/test_issuekrav.py` håller dem lika |
| `scripts/omradesskydd.py`, `scripts/subagentskydd.py`, `scripts/kommandotolk.py` | Hookarna som håller subagenterna till sina områden, och tolken för kommandon som de delar (Python, bara standardbiblioteket) |
| `scripts/betrodd*.py`, `config/betrodda.toml`, `.claude/settings.json` | Betrodd text (R9): skriptet som läser issues och PR:er och utelämnar text från andra än ägaren och projektets app, listan över betrodda, och hooken som nekar andra vägar |
| `scripts/granskarens_kommandon.py` | Visar i agentgranskningens logg vilka kommandon granskaren använde och vilka som nekades, och lämnar granskarens svar med nycklarna maskerade till publiceringen (R9 punkt 7) |
| `scripts/publicera_granskning.py` | Publicerar agentgranskningens sammanfattning och radkommentarer, i ett eget jobb utan AI (R9 punkt 7) |
| `.claude/omraden.json` | Testfilernas mönster. Ta med `tests/**` i alla språk, så att hookarnas prov i `tests/unit/` hör till testskrivaren, till exempel `["tests/**"]` (Python), `["**/*_test.go", "tests/**"]` (Go) eller `["tests/**", "src/**/tests.rs"]` (Rust) |
| `scripts/uppgifter.py` | Nästa lediga uppgifts-id (`python3 scripts/uppgifter.py nasta`) och beslutsnummer (`nasta-research`), kontrollen av unika beslutsnummer (`kontrollera-research`), avbockning efter merge och framdriften i fasernas issues och på boarden |
| `scripts/arkitektur*.py`, `scripts/tackning*.py`, `scripts/kravmatris*.py`, `scripts/grindinstallning.py` | Grindarnas kärna (Python, bara standardbiblioteket), med inställningen i `config/grindar.json` |
| `scripts/matt.py`, `scripts/matt_insamling.py` | Måtten i varje PR (kommentaren med tabell och trend) och historiken i `docs/matt/historik.json` efter merge |
| `scripts/dokumentandring.py` | Avgör i CI om bara dokument har ändrats sedan PR:ens senaste gröna commit, så att `make check-dok` räcker (R8 punkt 8) |
| `scripts/tidsgrans.py` | Kör ett kommando med en total tidsgräns (R8 punkt 10) |
| `scripts/adaptrar/` | Python-adaptrarna som lämnar beroendena och testerna till grindarna |
| `scripts/kontrollera_main.py` | Blir rött när en commit på `main` som inte är mergen av en PR ändrar något annat än det *Bocka av* skriver (R5 punkt 6) |
| `scripts/konflikter.py` | Etiketten `konflikt` på PR:er med textkonflikt, eller id- eller research-krock mot `main` |
| `agent/`, `scripts/agent*.py` | Sandlådan för autonoma sessioner (nono, macOS): starten, hookarna och projektets inställning `agent/projekt.json`. Se `docs/autonomt.md` |
| `scripts/agarens_godkannande.py` | Kontrollen *Ägarens godkännande* på PR:er som agentens app har skapat eller pushat till |
| `.github/workflows/` | `ci.yml` (arbetssättets prov, projektets `make check` och måtten i PR:en), `bocka-av.yml`, `konflikter.yml`, `kontrollera-main.yml`, `agentgranskning.yml` och `agarens-godkannande.yml` |
| `.github/dependabot.yml` | Veckovisa förslag för actions, också nya huvudversioner (R1 punkt 7). Projektet lägger till sitt språks ekosystem |
| `tests/unit/` | Proven för hookarna och skripten: `uv run --no-project --with pytest==8.4.2 --with pyyaml==6.0.4 --with pytest-xdist==3.9.0 python -m pytest -n 4 tests/unit`, eller projektets `make check` |

## Starta ett nytt projekt

Repot är en mall på GitHub. Ett nytt projekt är en kopia utan gemensam historik, och sessionen
körs i det nya repot, aldrig här.

1. Gå igenom `docs/uppstartschecklista.md`, avsnitt A (innan repot skapas).
2. Skapa repot från mallen och klona det. Kör kommandot i katalogen där du har dina repon, inte i
   Orcas katalog för worktrees (`~/orca/workspaces/`). Orca lägger projektets worktrees i
   `~/orca/workspaces/<namn>/`, och en klon där får dem inuti sig.

   ```sh
   gh repo create <org>/<namn> --template Zappiamo-AB/projektmall --public --clone
   ```

   `<org>` är organisationen eller kontot som bestämdes i avsnitt A. Repot är publikt som
   förval (`specs/001-arbetssatt/research/R7-publika-repon.md`): på GitHubs gratisplan får bara
   publika repon hemlighetsskanning och push-skydd, och CodeScene kostar för privata repon, liksom
   Actions-minuterna utöver det som ingår.
   Inga riktiga personuppgifter, användardata, loggar eller miljöns id hamnar i repot.

3. Lägg till repot som projekt i Orca och starta en Claude Code-session där.
4. Installera Spec Kit låst till en release, om `specify version` inte visar v1.5.1, och kör init
   i repot. Det kräver `uv` och Python med minst versionen i `.python-version` (R1). `--force` byter ut en äldre
   installation, som annars ligger kvar och saknar `--integration`:

   ```sh
   uv tool install --force specify-cli --from git+https://github.com/github/spec-kit.git@v1.5.1
   specify init --here --force --non-interactive --integration claude
   git status
   ```

   `--force` till init behövs eftersom katalogen inte är tom, och `--non-interactive` gör att init inte
   väntar på ett val. Kontrollera med `git status` vilka av mallens filer init har ändrat, och
   återställ dem med `git checkout -- <fil>`. Det gäller alltid
   `.specify/memory/constitution.md`, som init skriver över. Behåll de filer som init har lagt
   till, och mallens tillägg `issuekrav` (`.specify/extensions.yml` och `.specify/extensions/`).
   v1.5.1 var den senaste releasen när steget skrevs. Höj versionen i en vanlig PR efter
   att ha läst spec-kits ändringslogg.
5. Byt ut det som beskriver mallen själv: skriv om `README.md` och `SECURITY.md` för projektet,
   och lägg till en licensfil eller skriv i R1 att all rätt förbehålls.
6. Fyll i `namn` och `repo` i `agent/projekt.json`, och resten när sandlådan ska användas
   (`docs/autonomt.md`).
7. Välj teknikstacken med ägaren och skriv beslutet i `specs/001-arbetssatt/research/R1-teknikstack.md`.
   Fyll sedan i `config/grindar.json` för språket och kontexterna (`docs/grindar.md`).
   Mallen är oberoende av domänkodens språk. Arbetssättets verktyg kräver `python3` med minst versionen i `.python-version` (R1).
8. Kör `/speckit-constitution` och fyll i alla `[PROJEKT: …]`-platshållare.
9. Fortsätt med checklistans avsnitt B och C. En kopia från mallen får inte med rulesetet,
   etiketterna, hemligheterna, variablerna eller miljöerna. De står i avsnitt C.
10. Kör `/speckit-specify #n` på produktens behov. Hooken `issuekrav` hämtar kraven ur issuen och
    väntar på ägarens ja innan specen skrivs. Finns ingen issue svarar ägaren "utan issue".
    Lägg sedan korten på boarden efter skillen `boardkort`: uppstartslappar per område med
    detaljerna som sub-issues, och ett kort per user story i produktens första spec.

## Mallen och projekten

Det finns inget masterprojekt och ingen automatisk synk (`specs/001-arbetssatt/research/R2-mallen-och-projekten.md`).
Varje projekt äger sina kopior och tar själv initiativ till att pröva nyheter i mallen.

## Kända begränsningar

- Rust: enhetstester som står i samma fil som koden kan inte delas mellan testskrivaren och
  implementeraren. Lägg testerna i egna filer (`tests/` eller `src/**/tests.rs` med
  `#[cfg(test)] mod tests;`).
- Krav och scenarier har inget reservationsverktyg. De numreras i sin spec, där två sessioner som
  tar samma nummer får en textkonflikt i `spec.md`.
- Grindarna har adaptrar för Python. Ett projekt i Go eller Rust skriver sina egna
  (`docs/grindar.md`). Spårningen av anrop i ett scenarios tester (`make spar`) och täckningen per
  scenario finns inte i mallen.
- Sandlådan för autonoma sessioner fungerar bara på macOS, och skydden är prövade med nono
  0.84.0. Övriga kända hål står i `docs/autonomt.md`, *Kända begränsningar*.

## Ursprung

Version 1.34.0, 2027-01-02. En ändring i bara dokument på en grön PR kör `make check-dok` i stället för `make check` i CI, och täckningens och arkitekturens mått följer med från den gröna körningen, medan kravmatrisens räknas om (`scripts/dokumentandring.py` och `scripts/matt_insamling.py --fran`). Testkommandona har en total tidsgräns (`scripts/tidsgrans.py`), och arbetssättets prov körs parallellt med `pytest-xdist`. `docs/grindar.md` har tre regler för projekt med tunga jobb i CI, som inte är prövade i ett projekt än. Ett projekt som tar in versionen tar in `ci.yml`, de två skripten, proven, `scripts/agentskyddat.py` och `scripts/agentstopp.py` tillsammans och lägger till målet `check-dok` i sin `Makefile`. Utan målet körs hela kontrollen som förut (R8 punkt 8–11, R1 punkt 8, issue #85, #63 och #86). Tidigare: 1.33.0 (2027-01-01, ett uppdrag ber aldrig en roll om något som rollens gränser förbjuder, och `testskrivare` ändrar allt som matchar mönstren i `.claude/omraden.json`, också innehåll som en ögonblicksbild under `tests/data/`. Ett projekt som tar in versionen tar in `CLAUDE.md`, `.claude/agents/testskrivare.md` och `.claude/agents/implementerare.md` tillsammans, och rolländringarna gäller från nästa session (R3 punkt 10, issue #82)), 1.32.0 (2027-01-01, ett rött röktest i testmiljön stoppar driftsättningen till prod, och miljöns identifierare som ett arbetsflöde använder är miljöhemligheter, så att GitHub maskerar dem i publika loggar (constitution, R7 punkt 3). Jobb som kan få en molntoken installerar npm-paket med `npm ci --ignore-scripts` (`docs/uppstartschecklista.md`, avsnitt C). Huvudagenten kontrollerar förutsättningen i koden innan den föreslår en tolkning, och arbete utan task-id blir en uppgift eller issue innan sessionen slutar (R3 punkt 9). Ett projekt som tar in versionen ändrar sin constitution med ägarens godkännande, kör `/speckit-analyze`, lägger in identifierarna som miljöhemligheter före mergen och kontrollerar sina arbetsflöden mot raderna i checklistan (issue #64)), 1.31.0 (2027-01-01, hookarna för subagenterna delar en tolk för kommandon i `Bash`, så att rollernas gränser gäller oavsett hur kommandot är skrivet, också efter skalord och omslag och i ett annat skal. För de läsande rollerna nekas därför till exempel också `… | xargs rm`. Ett projekt som tar in versionen tar in `scripts/kommandotolk.py`, `scripts/subagentskydd.py` och `scripts/omradesskydd.py` tillsammans, annars startar inte hookarna (R3 punkt 5, issue #79)), 1.30.0 (2027-01-01, agentgranskningen i CI är två jobb: granskaren läser och svarar enligt ett JSON-schema, och jobbet `publicera`, utan AI, skriver sammanfattningen och radkommentarerna med `scripts/publicera_granskning.py` från `main`. Ett projekt som tar in versionen byter `agentgranskning.yml` i en egen PR med manuell granskning, tar med skriptet, skillen `granska-pr` och proven, och för in skriptet i den skyddade kärnan. Projektet behöver 1.24.0 (`scripts/betrodd_text.py` med `granskas`) och 1.26.0 (`scripts/granskarens_kommandon.py`) först eller samtidigt. Jobbet `granska` blir rött i den PR:en och inget publiceras, eftersom skripten på `main` är de gamla (R9 punkt 7, issue #78)), 1.29.0 (2027-01-01, alla actions i arbetsflödena kör på Node.js 24: `actions/checkout` v7, `astral-sh/setup-uv` v10, `actions/upload-artifact` v7 och `actions/download-artifact` v8. Ett prov fäller en action utan SHA eller tagg, med en äldre huvudversion eller som inte är kontrollerad. Dependabot föreslår också nya huvudversioner av actions. setup-uv rensar inte längre cachen innan den sparas (`prune-cache`), så den blir större. Ett projekt som tar in versionen byter actions i sina egna arbetsflöden och för in dem i `tests/unit/test_actions_node24.py`. `agentgranskning.yml` byts i en egen PR med manuell granskning, före provet. Pushen med deploy-nyckeln i *Bocka av* är inte prövad i mallen, som saknar nyckeln, så kontrollera den efter den första mergen (R1 punkt 7, issue #54)), 1.28.0 (2027-01-01, arbetsflödet *Kontrollera main* går igenom commitarna på `main` efter varje push och en gång per dygn, och blir rött när en commit som inte är mergen av en PR ändrar något annat än `specs/*/tasks.md` och `docs/matt/historik.json`. Ett projekt som tar in versionen sätter repo-variabeln `KONTROLLERA_MAIN_FRAN` före mergen (`docs/uppstartschecklista.md`, avsnitt C), annars kan uppstartens commits ge rött (R5 punkt 6, issue #58)), 1.27.0 (2026-12-31, skripten som CI kör (`scripts/agarens_godkannande.py`, `scripts/granskarens_kommandon.py`, `scripts/konflikter.py` och `scripts/uppgifter.py`) hör till den skyddade kärnan, så hooken och sandlådan nekar en autonom session att skriva i dem. Ett prov fäller om ett skript som ett arbetsflöde kör inte är skyddat. Ett projekt med egna skript i `scripts/` som arbetsflödena kör för in dem i `agent/projekt.json` när det tar in versionen (R6 punkt 2, issue #72). *Ägarens godkännande* har ett eget rött besked när ägaren är författare och någon annan har pushat (R6 punkt 7, issue #53). Måttkommentaren känns igen bara när den börjar med markören, och linjerna i trendgraferna har namn (R8 punkt 6, issue #55)), 1.26.0 (2026-12-31, agentgranskningens logg visar vilka kommandon granskaren använde och vilka som nekades, med `scripts/granskarens_kommandon.py` från `main`. Verktygens svar visas inte, och nycklar maskeras (R9 punkt 7, issue #70). Etiketten `granska-igen` ligger kvar på en PR från en fork, så att jobbet inte blir rött (R9 punkt 7, issue #67). Ett projekt som tar in versionen ser kommandona först när skriptet finns på `main`), 1.25.0 (2026-12-30, varje `actions/checkout` i arbetsflödena har `persist-credentials: false`, utom den i jobbet *bocka-av* som pushar med deploy-nyckeln. Ett prov går igenom alla arbetsflöden och fäller också ett undantag som inte behövs längre (issue #59). Ett projekt med egna arbetsflöden som tar in versionen sätter inställningen i dem, eller för in ett undantag med skäl i `tests/unit/test_utcheckningarna.py`. Avbockningen godtar `**Klara uppgifter**: T001` och varnar för andra former av raden. En rad i en HTML-kommentar över flera rader bockas inte av (R5 punkt 2, issue #52 och #69)), 1.24.0 (2026-12-30, agentgranskningen i CI läser PR:en och issues med `scripts/betrodd_text.py` och listan från `main`, och hoppas över med en kommentar när någon utanför `config/betrodda.toml` har skrivit i PR:en. Verktygsbotar står i fältet `verktygsbotar`, och konfliktkommentaren har en markör. Ett projekt som tar in versionen fyller i verktygsbotarna och lägger till markören i listan. Agentgranskningen av den PR:en blir röd, eftersom skriptet på `main` saknar `granskas`, så den granskas lokalt (R9 punkt 7, issue #57)), 1.23.0 (2026-12-30, agenterna läser issues och PR:er med `scripts/betrodd_text.py`, som utelämnar text från avsändare utanför `config/betrodda.toml`. En hook i `.claude/settings.json`, och samma kontroll i en autonom session, nekar de vanliga andra vägarna och `gh`-kommandon som den inte kan tolka. Ett projekt som tar in versionen fyller i listan (R9, issue #56)), 1.22.0 (2026-12-29, hooken i en autonom session prövar sökvägar med jokertecken och klamrar mot allt som de kan träffa, och samma regel gäller hur sökvägen än skrivs. Innehållet i en katalog kopieras inte till en överkatalog, en överkatalog byts inte ut med flaggor som `mv -T` och `ln -sfn`, och git hämtar den inte från en annan version än HEAD. Ett anrop som inte går att pröva i tid nekas (R6 punkt 3, issue #50)), 1.21.0 (2026-12-29, regeln för överkataloger gäller också målet för `mv`, `cp`, `ln` och `git mv`: en överkatalog som finns får vara målet (R6 punkt 3)), 1.20.0 (2026-12-29, undantag från ruff i koden, till exempel `# noqa`, `# ruff: ignore`, `# fmt: skip` och `# isort: off`, är förbjudna i alla `.py`- och `.pyi`-filer, och ett prov fäller dem. Ett projekt som tar in versionen rättar sina undantag i samma PR (R1 punkt 5, issue #25)), 1.19.0 (2026-12-29, katalogerna ovanför de skyddade filerna hör till skyddet, så hooken och sandlådan nekar en autonom session att flytta, byta ut eller ta bort dem. Oskyddade filer i dem går att skriva som förut (R6 punkt 3, issue #45)), 1.18.0 (2026-12-29, Spec Kits tillägg (`.specify/extensions.yml` och `.specify/extensions/`) hör till den skyddade kärnan, så hooken och sandlådan nekar en autonom session att skriva i dem (R6 punkt 2, issue #43)), 1.17.0 (2026-12-29, kraven i en issue hämtas och godkänns av ägaren innan `/speckit-specify` skriver en spec, med den obligatoriska `before_specify`-hooken `issuekrav` och regeln *Från issue till spec* i `CLAUDE.md`. Ett prov fäller om hooken tas bort, stängs av, blir valfri eller får ett `condition` (R3 punkt 8, issue #41)), 1.16.0 (2026-12-29, ett kriterium säger när något blir en uppgift i `tasks.md`, en sub-issue eller en issue i inkorgen, och constitution, efterarbetaren, `boardkort` och PR-mallen följer det (R3 punkt 7, issue #23)), 1.15.3 (2026-12-29, uppstartschecklistan säger vilka statusalternativ, fälttyper och arbetsflöden projektboarden ska ha (issue #37)), 1.15.2 (2026-12-28, prov fäller också `shell`, `defaults.run.shell` och `needs` för CI-jobbet *Arbetssättets verktyg*, och andra rader i ruffsteget än beslutets två (R1 punkt 5, issue #35)), 1.15.1 (2026-12-28, ett prov fäller `continue-on-error` och `if` på stegen i CI-jobbet *Arbetssättets verktyg* och på jobbet självt (R1 punkt 5, issue #34)), 1.15.0 (2026-12-28, skalskripten kontrolleras med shellcheck i CI och i målet `lint` i Makefile-exemplet, med en fast version ur `shellcheck-py` via uv. Ett prov håller versionen lika och kräver att varje skalskript i git omfattas (R1 punkt 6, issue #30)), 1.14.3 (2026-12-28, `agent/start.sh` avbryter när `find` misslyckas, med samma felhantering som för `git ls-files` (issue #31)), 1.14.2 (2026-12-28, pipefail-racet i kontrollen av undermoduler i `agent/start.sh` är rättat enligt SC2337, och starten avbryter när `git ls-files` misslyckas (issue #28)), 1.14.1 (2026-12-28, `agent/i_sandladan.sh` uppmanar till `brew install python@3.NN` när den fasta tolken saknas, som `agent/start.sh`, och proven kontrollerar felmeddelandet (issue #19)), 1.14.0 (2026-12-27, CI-jobben *Projektets kontroller* och *Måtten i PR:en* kör Python med versionen i `.python-version` via `actions/setup-python`, och ett steg fäller jobbet om `python3` har en annan version. *Projektets kontroller* installerar uv som *Arbetssättets verktyg* (R1 punkt 4)), 1.13.0 (2026-12-27, lint och formatering av Python med ruff: `ruff.toml` i roten är den enda ruffkonfigurationen, med en fast version som ett prov håller lika i `ruff.toml`, CI och Makefile-exemplet, och ett prov kräver att `target-version` stämmer med `.python-version` (R1 punkt 5)), 1.12.0 (2026-12-27, Pythonversionen står bara i `.python-version`: golvet för arbetssättets skript, CI och den fasta tolken i den autonoma sessionen, som stoppar om filen saknas eller inte har formatet `3.NN` eller `3.NN.N`. Ett prov fäller en hårdkodad version i arbetssättets filer (R1 punkt 4)), 1.11.0 (2026-12-26, arbetssättets skript och hookar kräver Python 3.12 eller nyare, och den autonoma sessionen kör dem med `/opt/homebrew/bin/python3.12 -E -s`, som sandlådan inte får skriva i, R1), 1.10.0 (2026-12-26, skillen `boardkort`: uppstartslappar per område med sub-issues, och produktens första spec på boarden från början (R3 punkt 6). Avbockningen känner igen PR-mallens rad i fetstil), 1.9.0 (2026-12-22, beslutens nummer med `nasta-research`, kontroll i CI och etiketten `konflikt` vid en krock, R5), 1.8.0 (2026-12-22, grindarna för arkitektur, täckning och kravmatris med adaptrar för Python, och måtten i varje PR, R8), 1.7.1 (2026-12-22, `specify init` med flaggorna i Spec Kit v1.5.1), 1.7.0 (2026-12-22, repot är en mall på GitHub och nya projekt är publika repon, R7), 1.6.0 (2026-12-21, sandlådan för autonoma sessioner från DJ Piggvar, med projektets inställningar i `agent/projekt.json`, och kontrollen *Ägarens godkännande*), 1.5.0 (2026-12-21, kontrollerna i CI), 1.4.0 (2026-12-21, roller, granskningsflöde och startspec), 1.3.0 (2026-12-21, säkerhetsanalysen), 1.2.0 (2026-12-20), 1.1.0 (2026-12-14, constitution 2.6.0) och 1.0.0 (2026-12-12, constitution 2.3.1).
