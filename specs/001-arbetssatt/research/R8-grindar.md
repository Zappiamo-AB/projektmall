# R8. Grindarna är oberoende av språk

Del av [research för 001-arbetssatt](../research.md).

**Beslut**:

1. Arkitekturgrinden, täckningsgrinden och kravmatrisens grind följer med mallen, med en kärna i
   Python som bara använder standardbiblioteket. Kärnan jämför med en baslinje som bara får bli
   bättre, och ändrar aldrig baslinjen själv (`docs/grindar.md`).
2. Det som beror på domänkodens språk lämnas av adaptrar, kommandon som skriver JSON på stdout:
   beroendena mellan kontexterna och testerna med märkningar. Täckningen läses som LCOV, som de
   flesta språk kan skriva. Kommandona står i `config/grindar.json`.
3. Python-adaptrarna följer med, eftersom det första projektet från mallen är skrivet i Python.
   För Go och Rust beskriver `docs/grindar.md` vad adaptern ska lämna.
4. Dubbletterna hittas med jscpd och filerna som ändras ihop med gitloggen, som redan fungerar
   för alla språk. Testfilerna i historiken är de som matchar `.claude/omraden.json`.
5. Grindarna, inställningen, baslinjerna och `scripts/adaptrar/` hör till kärnans skydd för
   autonoma sessioner (R6).
6. Varje PR får en kommentar med måtten och trenden över de senaste mergarna, och historiken
   sparas i `docs/matt/historik.json` efter varje merge. Måtten räknas utan skrivrätt i jobbet
   som kör PR:ens kod, och kommentaren skrivs i ett eget jobb med skripten från `main` (R7
   punkt 5). Täckningen av TypeScript under e2e i DJ Piggvar ersätts av täckningen med alla
   nivåer.

   Bara en kommentar från `github-actions[bot]` som börjar med markören är måttkommentaren och
   uppdateras. En kommentar som citerar markören längre ner räknas inte (#55).

   Varje linje i trendgraferna har ett kort namn, `line "<namn>" [...]`, som Mermaid visar i
   grafens förklaring från version 11.17.0
   ([dokumentationen](https://mermaid.js.org/syntax/xyChart.html)). Raden *Linjerna i ordning*
   under grafen har samma namn. GitHub visade namnen med Mermaid 12.4.1 och nyckelordet
   `xychart-beta` (Zappiamo-AB/dj-piggvar#239). Namnen är unika inom en graf:

   | Graf | Mått | Namn |
   |---|---|---|
   | Täckning i procent | `tackning` | Grindens nivåer |
   | Täckning i procent | `tackning_alla` | Alla nivåer |
   | Arkitekturens antal | `cykler` | Cykler |
   | Arkitekturens antal | `beroenden` | Beroenden |
   | Arkitekturens antal | `par` | Par som ändras ihop |
   | Arkitekturens antal | `dubbletter` | Dubbletter |
7. Spårningen av anrop i ett scenarios tester (`make spar`) och täckningen per scenario tas inte
   med, eftersom de kräver språkets egen instrumentering. De står som kända begränsningar.

8. **En ändring i bara dokument på en grön PR kör inte om `make check`** (ägarens beslut
   2027-01-02, issue #85).
   - Bara steget `make check` i jobbet *Projektets kontroller* hoppas över, och då körs steget
     `make check-dok` i stället. Jobbet behåller sitt namn och blir grönt, så att PR:en går att
     merga. Jobbet *Arbetssättets verktyg* körs alltid helt, eftersom proven läser dokument, till
     exempel `docs/grindar.md`.
   - Ett dokument är en `.md`-fil i `specs/` eller `docs/`, eller någon av filerna `CLAUDE.md`,
     `README.md` och `.specify/memory/constitution.md` i roten. Allt annat kör hela kontrollen,
     också kontrakt och data i `specs/` och `docs/` (till exempel YAML och JSON), `.claude/`,
     `.github/` och `config/`. Listan står bara i `scripts/dokumentandring.py`. En fil som byter
     namn räknas med både det gamla och det nya namnet.
   - Jämförelsen görs mellan PR:ens senaste commit och den senaste tidigare commiten i PR:en där
     jobbet *Projektets kontroller* blev grönt och steget `make check` kördes och blev grönt. En
     commit där steget hoppades över räknas alltså inte, utan skriptet letar vidare bakåt.
   - Har en commit flera körningar gäller den senaste. Är den inte grön räknas inte commiten. En
     grön körning av PR:ens senaste commit räknas inte, till exempel när PR:en öppnas igen. Efter
     en force push bakåt räknas bara commitarna som finns kvar i grenen.
   - Hela kontrollen körs när det inte finns någon sådan commit, när den inte är en föregångare
     till den senaste (ombasering eller force push), när det finns en merge-commit mellan dem,
     när inget har ändrats mellan dem, när `Makefile` saknar målet `check-dok`, när jämförelsen
     eller anropet till GitHub misslyckas, och alltid vid push till `main`.
   - **Accepterad risk** (ägarens beslut 2027-01-02, förgranskningen av PR #87): jämförelsen ser
     inte att `main` har fått ny kod sedan den gröna körningen. Krockar den med PR:en utan en
     textkonflikt syns felet först i den hela kontrollen på `main` efter mergen. Samma risk finns
     när en grön PR mergas utan en ny push. Valdes bort: att köra allt när `main` har gått vidare,
     eftersom vinsten då uteblir när flera PR:er mergas samma dag.
   - Beslutet fattas i ett steg i samma jobb, inte i ett eget jobb. Ett jobb vars `needs`
     fallerar hoppas över, och då blockerar det kanske inte en merge (R1 punkt 5).
   - `scripts/dokumentandring.py` skriver utdata `dokument` (`ja` eller `nej`), `gron` (den gröna
     commiten) och `korning` (dess körning), och säger i jobbets sammanfattning vilken grön
     commit resultatet bygger på, eller varför allt körs. Det avslutas med 0 också när
     jämförelsen misslyckas, eftersom svaret då är `nej`.
   - Måtten följer med: artefakten `matt` hämtas från den gröna körningen till katalogen
     `matt-gron/`, och täckningens och arkitekturens mått tas därifrån. Kravmatrisens mått räknas
     om, eftersom de läser `spec.md`, som är ett dokument (agentgranskningen av PR #87):
     `python3 scripts/matt_insamling.py --fran matt-gron/matt.json`. Resultatet sparas som en ny
     artefakt `matt`, så att kommentaren och *Bocka av* (punkt 6) hittar det. Ett mått som saknas
     i filen blir `null`. Saknas artefakten skrivs en notis, och inga mått sparas. Går filen inte
     att läsa fallerar insamlingen, och inga mått sparas.
   - Jobbet får `actions: read` utöver `contents: read`, för att läsa körningarna. Det har
     fortfarande ingen skrivrätt.
   - Skriptet hör till kärnans skydd för autonoma sessioner (R6).
9. **`make check-dok`** i Makefile-exemplet kör målen `lint` och `kravmatrisgrind` och proven att
   uppgifts-id:na och beslutsnumren är unika. Det används lokalt och i CI enligt punkt 8 (ägarens
   beslut 2027-01-02, issue #63 och #85). Ett projekt med egna tester som läser dokument lägger
   till dem i målet.
10. **Varje testkommando har en total tidsgräns** med
    `python3 scripts/tidsgrans.py <sekunder> -- <kommando> [argument ...]` (ägarens beslut
    2027-01-02, issue #63), eftersom macOS saknar GNU `timeout`. Skriptet kommer från
    Zappiamo-AB/musiksortering.
    - Kommandot ärver stdin, stdout och stderr, och skriptet svarar med kommandots slutkod. Ett
      kommando som dödades av en signal ger 128 plus signalens nummer.
    - När gränsen överskrids avbryts hela processgruppen, också barnprocesserna, slutkoden är 124
      och stderr säger vilket kommando och vilken gräns det gällde.
    - Avbryts skriptet med SIGINT, SIGTERM eller SIGHUP (en stängd terminal) avbryts
      processgruppen också.
    - SIGKILL kan skriptet inte fånga. Stop-hooken i en autonom session (`scripts/agentstopp.py`)
      skickar därför SIGTERM till gruppen för `make check` när tiden är slut, väntar högst några
      sekunder och skickar sedan SIGKILL, så att testkommandot inte lämnas kvar.
    - Ett kommando som inte går att starta ger 127. Fel argument, och en gräns som inte är ett
      ändligt tal större än 0, ger ett felmeddelande och en slutkod skild från 0.
    - Skriptet hör till kärnans skydd för autonoma sessioner (R6).
11. **Tre regler för CI i projekt med tunga jobb**, oavsett teknikstack (ägarens beslut
    2027-01-02, issue #86). Mallen har inga sådana jobb, så reglerna är vägledning i
    `docs/grindar.md` och frågor i uppstartschecklistan. De är inte prövade i ett projekt än
    (Zappiamo-AB/dj-piggvar#272).
    - Tungt granskningsunderlag, till exempel skärmbilder och video, skapas när PR:en blir klar
      för granskning och sedan vid varje push, inte i utkast. En etikett kan starta det tidigare.
      Kontrollerna som krävs för merge körs i utkast som vanligt.
    - Det som hämtas i varje körning cachas per version, eller avbryts och försöks igen efter en
      kort stund.
    - Samma tester körs en gång per push, och resultatet delas som en artefakt. Jobb som inte
      beror på varandra körs parallellt. Jobbet som kör PR:ens kod får bara läsa.

**Motivering**: Grindarna i DJ Piggvar (research R42 och R43 där) var skrivna för Python, med
grimp, coverage.py och pytests insamling. Mallen ska fungera för Go och Rust också, och ägaren
valde 2026-12-22 en gemensam kärna med adaptrar framför en kopia per språk. Jämförelsen med
baslinjen, cyklerna, dubbletterna och historiken är samma i alla språk, så den skrivs en gång.
Det som skiljer, hur beroenden och märkningar läses, är litet och går att skriva i projektets
eget språk. Ägaren valde också att alla tre grindarna kommer i en PR, och bad sedan att måtten i varje PR
skulle följa med.

**Alternativ som övervägdes**:

- Kopiera Python-versionen med sökvägarna i en inställningsfil. Snabbast, men grindarna hade
  bara fungerat för Python.
- Bara beskriva grindarna i constitution och checklistan och låta varje projekt skriva egna.
  Det hade gett olika grindar i varje projekt och mer arbete i varje.
- grimp för Python-adapterns beroenden. Adaptern läser i stället importerna med `ast`, så att
  den inte kräver något beroende och kan köras med datorns `python3`.
- `paths-ignore` för dokumentändringar (punkt 8). Ett arbetsflöde som hoppas över lämnar en krävd
  kontroll väntande, och filtret ser till hela PR:en, inte till det som har ändrats sedan den var
  grön.
