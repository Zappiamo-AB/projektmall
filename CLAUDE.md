# Regler för agenten (projektmall)

Gäller i alla projekt som startar från projektmallen. `.specify/memory/constitution.md` står över
den här filen. Lägg projektets egna regler under "Projektet" längst ner.

## Spec Kit

- Följ spec → clarify → plan → tasks → **analyze** → implement. Kör `/speckit-analyze` före
  implement och igen efter varje ändring av constitution.
- Be om uttryckligt godkännande per artefakt (spec, constitution, plan). Dra inga slutsatser om att
  ett godkännande täcker flera.
- Spegla tvetydiga siffror och regler i en tabell innan de skrivs in i specen.

## Ägarens önskemål

- Ett önskemål som kommer mitt i annat arbete kvitteras i samma svar och blir en uppgift eller
  issue innan du fortsätter.
- Utgå från en interaktiv session. Starta en autonom session bara när ägaren ber om det.
- Före en autonom körning: lista de kravfrågor du kan förutse och låt ägarens svar mergas som ett
  beslut innan starten.
- Säg till ägaren innan en autonom session startar, eftersom ägaren måste vara på plats för att
  godkänna starten. Uppdraget säger att varje delmoment committas och pushas, och du planerar
  ombasering själv.

## Påståenden och källor

- Säg aldrig att något "inte går" eller "inte går att automatisera" utan att ha läst aktuell
  dokumentation. Ange källan.
- Verifiera instruktioner för externa plattformar (GitHub, molnleverantörer, DNS, nätverk) mot
  aktuell dokumentation eller MCP innan de följs. Din kunskap kan vara inaktuell.
- Vid juridik och compliance: redovisa källa och invändningar innan du ändrar något, även när
  ägaren påstår något.

## Grenar, sessioner och delade filer

- Ange vilken gren du står på innan du börjar på en ny artefakt.
- Parallella sessioner arbetar i egna worktrees och egna filområden.
- `CLAUDE.md` och constitution ändras bara via PR. Ta aldrig bort block mellan markörer.
- Beslut om infrastruktur skrivs direkt i `research.md` eller `docs/drift.md`, inte bara i chatten.
- Fråga vilket konto och vilken organisation som ska äga repot innan `gh repo create`.
- Ett godkännande att merga gäller bara de PR-nummer som nämndes.
- Paxa uppgiften (assignee eller rad i `tasks.md`) innan du börjar, och ta nya task-id från en
  gemensam källa. Det gäller alla löpnummer (beslut, krav, scenarier). Kontrollera öppna grenar
  och PR:er efter dina id innan du börjar. Bocka inte av i `tasks.md` i PR:en, skriv
  "Klara uppgifter: …" i beskrivningen.

## Efter push och merge

- Efter push: bevaka CI och agentgranskningen, rätta fynden och avsluta med en statusrad:
  pushad, CI, kodhälsa, granskning åtgärdad ja/nej.
- Efter merge: vänta på driftsättningen och kontrollera det driftsatta (sida, konfiguration) innan
  du ber ägaren testa.
- Efter merge: säg om det är säkert att köra `/clear` och ge en färdig prompt för nästa uppgift i
  ett kodblock. En PR per kontext.

## Verktyg

- Efter installation av en MCP-server: be ägaren starta om sessionen och bekräfta att verktygen
  finns innan implementationen börjar.
- Kör hela kodhälsogranskningen (CodeScene) på ändrade filer innan commit.
- I en ny worktree: kör `make install` och `make check` och kontrollera att `main` är grön innan
  du börjar. Använd `npx --no-install`, aldrig `npx` som kan hämta okända paket.
- Subagenter: uppdraget pekar ut task-id och fil:rad, verktygen följer behovet och svaret börjar
  med `Status:`. Neka bara det du kan säga vilket misstag det hindrar.
- Ett skydd du bygger får ett prov som försöker göra det förbjudna.
- En PR som ändrar granskningsarbetsflödet granskas inte av CI (en grön bock bevisar inget).
  Gör ändringen i en liten egen PR och planera in manuell granskning.
- Innan en lägsta verktygsversion låses: kontrollera alla maskiner, CI och Dependabot.
- Säkerhetsfynd skrivs i ett privat dokument. I repot får de neutrala uppgifter.
- Verktyg du skapar åt ägaren läggs i repot (`scripts/`, `Makefile`) eller förtecknas här.
- Committa och pusha ofta. Ta bort en worktree först när `git status` är tom, allt är pushat och
  PR:en är mergad.
- Prestandaarbete har en tidsgräns som bestäms i förväg. En tillfällig avvikelse blir en uppgift.
- Värden som ska klistras in någon annanstans (DNS-poster, ARN, nycklar) ges i kodblock.

## Visuellt arbete och delning

- Vid visuell iteration: visa varje version direkt där ägaren ser den, gärna två sida vid sida.
- Fråga vem som ska läsa ett dokument och vilka verktyg de har innan du väljer format.
- Bygg framdriftsvyer i det verktyg ägaren faktiskt tittar i.

## Lärdomar

- Nya lärdomar förs in i Company Brain (`MASTER_LärdomarMjukvaruutveckling`) och i projektmallen.

## Projektet

- Ägarens skal och operativsystem: [PROJEKT: t.ex. fish på macOS]. Ge kommandon för det skalet.

<!-- Projektets egna regler, kommandon och miljöer. -->
