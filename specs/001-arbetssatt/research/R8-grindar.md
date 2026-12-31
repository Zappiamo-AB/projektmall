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
