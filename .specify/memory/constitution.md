<!--
Mall-constitution 1.1.0 (projektmall, 2026-12-14: stoppregel för härdning, prov av skydd,
granskning med frisk kontext, mobilvy, full kodhälsogranskning, framdrift via CI). Ersätt alla [PROJEKT: …] och stryk principer som inte
gäller, med motivering i planens tabell för komplexitet. Källa: MASTER_LärdomarMjukvaruutveckling.
-->

# [PROJEKT: namn] Constitution

## Core Principles

### I. Specen styr (NON-NEGOTIABLE)

- Ingen implementationskod skrivs innan specen är godkänd av ägaren.
- Arbetet följer Spec Kit: constitution → spec → clarify → plan → tasks → **analyze** → implement.
  `/speckit-analyze` är en grind före implement och körs igen efter varje ändring av constitution.
- Spec, constitution och plan godkänns var för sig, med uttryckligt godkännande per artefakt.
- Ändrat beteende börjar som en ändring i specen, inte i koden.
- Funktioner levereras som små vertikala skivor. Varje arbetspass slutar med något som fungerar.
- Specen innehåller konkreta exempel med värden (t.ex. belopp) som blir testfall. Tvetydiga
  siffror speglas tillbaka till ägaren innan de skrivs in.
- Varje success criterion har minst ett test eller en uppgift i `tasks.md` som mäter det.
- Specfasen innehåller en benchmark mot liknande system (`specs/<nr>/benchmark.md`) med luckor
  och förslag. Formatet väljs efter vem som ska läsa den.
- Beslut dokumenteras i `research.md` i ADR-form: beslut, motivering, alternativ som valdes bort.

### II. Verifierbar logik

- Affärsregler implementeras som rena funktioner. Regler som kan ändras ligger som data.
- Varje acceptansscenario har ett automatiserat test som refererar till scenariots id
  (`test_us1_s3_…`). Webbläsartester sparar en skärmbild av slutläget som bevis.
- Tester skrivs före eller tillsammans med koden och har fallerat minst en gång.
- Kärnlogiken har [PROJEKT: t.ex. 100 %] grentäckning.
- Ägaren validerar genom tester och bilder, inte genom att läsa varje rad.
- Webbläsartester körs även i en mobil viewport från första sidan. Efter driftsättning kontrolleras
  sajten på en riktig telefon.

### III. Hög kodhälsa

- CodeScene Code Health ≥ 9 för ny och ändrad kod (nya filer 10,0). En PR får inte sänka betyget i
  en fil. Kör hela kodhälsogranskningen före commit, inte bara poängen: en kritisk regel fäller
  grinden även vid hög poäng.
- Lint, formatering och strikt typkontroll utan varningar.
- Koden skrivs för en granskare som inte är expert i språket: tydliga namn, korta funktioner.
- Beroenden läggs bara till med motivering i planen.

### IV. Domändriven design

- Koden delas i avgränsade kontexter enligt `docs/doman/kontextkarta.md`. Varje kontext har
  lagren `doman` (ren kod utan I/O), `tillampning` (användningsfall och portar) och `adaptrar`.
  Beroenden pekar inåt.
- Kontexter talar bara via publicerade gränssnitt eller domänhändelser.
- Domänspråket följer `docs/doman/ordlista.md`. Samma ord i spec, kod, tester och gränssnitt.
  Nya begrepp läggs in i samma PR.
- Värdeobjekt är oföränderliga och validerar sig själva. Aggregat skyddar sina invarianter.
- Taktiska mönster används bara där de behövs. Djupet (strategisk/taktisk DDD) bestäms med ägaren
  i planen.
- En automatisk arkitekturkontroll i CI (t.ex. import-linter) underkänner brott, och ett test visar
  att kontrollen fångar ett brott.

### V. Pragmatisk utveckling (The Pragmatic Programmer)

- **DRY**: varje kunskap har en enda auktoritativ källa. Det gäller även designsystemet: ett
  master, och synken är automatiserad eller dokumenterad.
- **Ortogonalitet**: en ändring påverkar en kontext.
- **Reversibilitet**: externa tjänster ligger bakom portar.
- **Spårljus**: varje ny kedja byggs först tunn hela vägen till produktion. Första skivan är ett
  spårljus.
- **Inga krossade fönster**: fel och varningar åtgärdas direkt eller blir en uppgift i `tasks.md`.
- **Automatisering**: det som görs mer än två gånger automatiseras.
- **YAGNI**: inget byggs för behov som inte finns i en godkänd spec.

### VI. Miljöer från början

- Projektet har minst miljöerna **local**, **test** och **prod**, beskrivna i planen innan första
  implementation. [PROJEKT: adresser och hur test skiljer sig från prod, t.ex. noindex, sandlåda
  för mejl, eget dataset.]
- Merge till `main` driftsätter till test, kör röktester och driftsätter sedan till prod.
- Driftsättningskedjan (CI, OIDC, rättigheter) provas med en tom ändring innan riktig kod mergas.

### VII. Infrastruktur som kod och kostnad

- All infrastruktur definieras som kod. Manuella steg är engångssteg som dokumenteras i
  `docs/drift.md` med datum och vem.
- Plattformens begränsningar (regioner, policyer, kontotyp) läses in och skrivs in här innan
  infrastrukturen designas. [PROJEKT: t.ex. AWS-region och undantag.]
- Kostnadsmål: [PROJEKT: belopp per månad]. Ett budgetlarm finns från dag ett.

## Säkerhet, integritet och juridik

- Inga hemligheter i repot. CI når molnet via OIDC med minsta möjliga behörighet.
- Publika tjänster har från start: företagsuppgifter (juridisk person, org.nr), integritetssida,
  lista över personuppgiftsbiträden, villkor och momsuppgifter där priser visas.
- Juridiska bedömningar har en angiven källa.
- Ett skydd (hook, sandlåda, behörighet) räknas först när ett prov som försöker göra det förbjudna
  har visat att det håller.
- Innan något härdas bestäms när det är bra nog. När granskningen bara hittar varianter av samma
  lucka avrundas arbetet efter en eller två rundor och resten blir en issue. Undantag: hål som når
  produktion eller hemligheter.
- Personuppgifter samlas in minimalt och raderas efter en lagringstid som anges i specen.
- Bilder: vanlig bildbehandling är tillåten, generativ redigering av verkliga motiv är det inte.
  Personer ska inte gå att känna igen utan samtycke, och metadata tas bort. Bildbehandling görs med
  skript i repot så att den kan köras om.

## Arbetsflöde och kvalitetsgrindar

- `main` ska alltid gå att driftsätta. Korta grenar och PR:er, Conventional Commits.
- `main` har grenskydd från dag ett: PR och grön CI krävs, även för administratörer. Grenar tas
  bort automatiskt efter merge.
- Varje PR länkar till sina task-id i `tasks.md` och skriver "Klara uppgifter: …" i beskrivningen.
  CI bockar av i `tasks.md` efter merge, så att parallella PR:er inte krockar i filen.
- En uppgift har en ägare och markeras som pågående innan arbetet börjar.
- Varje PR granskas av en ny agentsession med frisk kontext efter att CI gått igenom. Blockerande
  fynd rättas i PR:en, formuleringsförslag samlas till en senare PR.
- Varje PR som kan ändra det som syns får visuellt granskningsunderlag: bevis per
  acceptansscenario, före- och efterbilder på dator och mobil och video av huvudflöden. PR:er som
  bara ändrar specar, dokument, infrastruktur eller tester utanför webbläsaren hoppar över det
  (`paths-ignore`). Granskningsjobbet är därför inte ett obligatoriskt krav i grenskyddet.
- Ett godkännande att merga gäller de PR-nummer som nämns.

## Governance

- Constitution står över andra arbetssätt. Planer kontrolleras mot den (Constitution Check).
- Ändringar görs via PR, en i taget, rebasade på `main` innan versionen sätts. Semver: MAJOR om en
  princip tas bort eller omdefinieras, MINOR om en läggs till, PATCH för förtydliganden.
- Varje ändring har en Sync Impact Report överst med påverkade mallar och filer.
- Löpande vägledning för agenten finns i `CLAUDE.md`.

**Version**: 1.0.0 | **Ratified**: [PROJEKT: datum] | **Last Amended**: [PROJEKT: datum]
