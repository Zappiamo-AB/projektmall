# R6. Autonoma sessioner

Del av [research för 001-arbetssatt](../research.md).

**Beslut**:

1. En autonom session körs i en sandlåda (nono på macOS) och arbetar som projektets
   GitHub-app, aldrig som ägaren. Appen är installerad bara på projektets repo. Sessionen ser
   aldrig appens nyckel, appens token eller Claude-inloggningen: nonos proxy lägger på dem
   utanför sandlådan, och bara anropen i `scripts/agentprofil.py` släpps igenom. Merge,
   rulesets och GraphQL är stängda.
2. Allt som skiljer projekten åt står i `agent/projekt.json`: namn, repo, appen, de skyddade
   filerna och katalogerna, nätverkets värdar och nonos basprofil
   (`scripts/agentprojekt.py`). Kärnans skydd står i koden (`scripts/agentskyddat.py`) och
   gäller i alla projekt: specarna, constitution, Spec Kits tillägg
   (`.specify/extensions.yml` och `.specify/extensions/`), `.claude/`, `.github/`, `agent/`,
   `.mcp.json`, skyddsskripten, listan och skripten för betrodd text (R9),
   `Makefile` och skripten som CI kör: varje skript i `scripts/` som ett arbetsflöde i
   `.github/workflows/` kör, och de moduler i `scripts/` som det importerar. Sessionen får läsa och
   köra dem, till exempel `scripts/uppgifter.py nasta`. Skript som bara projektets egna
   arbetsflöden kör står i `agent/projekt.json`. Går inställningen inte att läsa nekar
   hooken alla anrop.
3. Sandlådan skrivskyddar kärnan och projektets skyddade filer, och en `PreToolUse`-hook
   (`scripts/agentskydd.py`) nekar förstörande kommandon, skrivning till skyddade filer, nya
   beroenden och kommandon som når ut ur sessionen, med ett skäl som agenten kan agera på.
   Katalogerna ovanför det skyddade, till och med worktreens rot, går inte att flytta, byta ut
   eller ta bort, men det oskyddade i dem är skrivbart. Regeln gäller också målet för `mv`,
   `cp`, `ln`, `install` och `git mv`: en överkatalog som finns får vara målet, men inget får läggas på
   dess plats med dess namn. Det gäller också när en flagga (`-T`, `-h`, `ln -n`, `ln -F`) gör
   målet till källans nya namn, och `cp` får inte kopiera innehållet i en katalog (`src/.`,
   `src/`) till en överkatalog. `git checkout`, `git restore` och `git reset` får inte hämta en
   överkatalog från en annan version än `HEAD` och indexet. Listan räknas fram ur de skyddade
   filerna och katalogerna (`scripts/agentskyddat.py`) och gäller i hooken och sandlådan. För
   `specs/` och specarnas kataloger gäller regeln i hooken, och i sandlådan när projektet
   skyddar något där.
   Hooken jämför en sökväg med jokertecken (`*`, `?`, `[…]`) eller klamrar (`{a,b}`) med det
   skyddade som mönster, utan att läsa disken. Kan mönstret träffa något skyddat, eller en
   överkatalog som ska stå kvar, nekas kommandot. I git går jokertecknen också över `/`,
   och en sökväg med gits egen skrivning (`:` först, eller bakstreck) nekas i de
   git-kommandon som skriver filer. Det som inte går att pröva nekas: `..` efter ett led
   med jokertecken, `cd` till ett jokertecken, ett ord följt av en parentes (men inte
   `$(…)`), fler än 64 alternativ i ett ord och en prövning som tar mer än fem sekunder.
   Hooken är ett skyddsräcke och inte en tolk för hela skalet. Gränserna är sandlådan och
   GitHub.
4. En session får sluta bara när `make check` är grön, efter en fråga till ägaren
   (`python3 scripts/agentskydd.py fraga '…'`) eller när tiden är slut (Stop-hooken
   `scripts/agentstopp.py`). Efter 30 minuter tillåts bara överlämning, och efter 35 minuter
   stoppas sessionen. Varje beslut skrivs i ett revisionsspår.
5. Starten (`agent/start.sh`) körs alltid från en klon av `main` utanför alla worktrees, så att
   en gren inte kan ändra sina egna skydd. Hookarna kopplas in med `--settings` från klonen,
   och sessionens egna användarinställningar läses inte.
6. Hemligheterna läses ur 1Password med ett tjänstekonto som bara når agentens valv, efter
   ägarens godkännande med Touch ID. En start utan Touch ID görs bara när en människa
   uttryckligen ber om det.
7. Rulesetet `main` kräver kontrollen *Ägarens godkännande* i ett projekt som kör autonoma
   sessioner (`.github/workflows/agarens-godkannande.yml`). Appen behöver skrivrätt för att
   pusha, och med den kan den merga en grön PR. Kontrollen är röd tills en administratör har
   godkänt den senaste commiten.

   GitHub låter inte författaren godkänna sin egen PR. Sessionen öppnar därför själv utkastet, så
   att appen står som författare. En röd kontroll får ett eget besked när allt detta gäller:
   PR:ens författare är ägare, grenen finns i samma repo, och minst en av de kända som har pushat
   är inte ägare. Beskedet är *Ägaren kan inte godkänna sin egen PR. Stäng den och låt appen öppna
   en ny från samma gren.* Bara texten skiljer: vad som gör kontrollen grön ändras inte. En PR från
   en fork, en PR där det är okänt vem som har pushat och en PR som någon annan än en ägare har
   öppnat behåller det vanliga beskedet.
8. Huvudagenten som startar en session svarar själv på sessionens frågor, utom frågor om
   säkerhet, krav, arbetssättet och avvikelser från constitution, som går till ägaren.
   Dialogen står i PR:en (skillen `autonom-session`).
9. Ett nytt projekt startar med interaktiva sessioner. Sandlådan används när ägaren ber om
   det, och skydden prövas först med en session som försöker göra det förbjudna.

**Motivering**: I DJ Piggvar tog autonoma sessioner uppgifter från start till utkast till PR
på några minuter. Det som höll var lagren: sandlådan och GitHub som gräns, hooken som tydligt
besked och ägarens godkännande som sista spärr. Hålen som hittades (länkar till skyddade
filer, skript som sessionen själv skriver, ett skrivbart revisionsspår) står som kända
begränsningar i `docs/autonomt.md`. Inställningen i `agent/projekt.json` gör att samma kod
fungerar i projekt med andra språk, värdar och skyddade filer.

Spec Kits tillägg hör till kärnan eftersom hookarna där styr arbetssättet, till exempel
`issuekrav` (R3 punkt 8). Provet som fäller en avstängd hook räcker inte, eftersom en session
kan ändra provet. Resten av `.specify/` är skrivbart, eftersom Spec Kit skriver `feature.json`
där (ägarens beslut 2026-12-29, #43).

Skripten som CI kör hör till kärnan eftersom de tas från `main` och körs med rättigheter eller
hemligheter som en session inte har (ägarens beslut 2026-12-31, #72).
`scripts/agarens_godkannande.py` avgör om appens PR kräver ägarens godkännande,
`scripts/granskarens_kommandon.py` maskerar nycklar i agentgranskningens logg (R9 punkt 7),
`scripts/publicera_granskning.py` publicerar granskningen med skrivrätt i PR:en (R9 punkt 7),
`scripts/uppgifter.py` körs med deploy-nyckeln och boardens token, och `scripts/konflikter.py`
skriver i issues och PR:er. `scripts/kontrollera_main.py` avgör om en commit på `main` är otillåten
(R5 punkt 6). En ändring gäller först efter ägarens merge, så skyddet är ett extra
skyddsräcke. Priset är att skripten inte kan ändras i en autonom session.

Det egna beskedet när ägaren är författare släpper inte igenom något nytt (ägarens beslut
2026-12-31, #53). Skriptet känner inte till appens namn, så beskedet visas också när någon annan
än appen har pushat. Rådet är detsamma då. Har repot två administratörer kan den andra godkänna
PR:en, och kontrollen blir grön som förut. Skriptet ser bara dem som är inblandade i PR:en, så
beskedet visas också då.

Ett skydd för en fil gäller dess sökväg. Därför hör katalogerna ovanför till skyddet (ägarens
beslut 2026-12-29, #45). Bara katalogen själv skyddas, inte innehållet, så att till exempel
`.specify/feature.json` går att skriva. En överkatalog som saknas skapas av ägaren, inte av en
session.

Jokertecken jämförs som mönster och slås inte upp på disken (ägarens beslut 2026-12-29, #50).
Svaret beror då inte på vilka filer som finns, och ett tidigare led i samma kommando kan inte
ändra det. Priset är att till exempel `mv src/texter/* docs/` nekas också när filerna är
oskyddade. Då skriver sessionen filerna med namn. Reglerna för jokertecken, skrivsätt och andra
versioner i git kommer från DJ Piggvar.

**Alternativ som övervägdes**:

- *Bara hookar, ingen sandlåda*: en hook ser bara anropet, inte vad ett skript gör.
- *En container i stället för nono*: tyngre att starta, och skydden i DJ Piggvar var redan
  prövade med nono. Linux behöver ändå en annan lösning, eftersom skrivskydden bygger på
  macOS Seatbelt.
- *Projektets skydd i koden, som i DJ Piggvar*: varje projekt skulle få ändra skyddsskripten,
  och mallens förbättringar skulle bli svåra att ta in.
- *Slå upp jokertecken på disken*: färre kommandon nekas i onödan, men svaret beror på vad som
  finns när hooken prövar och inte när kommandot körs.
- *Grön när ägaren är författare och appen har pushat*: då kan appens kod mergas utan att någon
  har godkänt den.
- *Hela `.specify/` skyddat*: Spec Kit skriver `.specify/feature.json` under arbetet.
- *Sessionen under ägarens GitHub-konto*: en session skulle kunna merga och ändra rulesets.
