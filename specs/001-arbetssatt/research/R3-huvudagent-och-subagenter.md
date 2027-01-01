# R3. Huvudagent och subagenter

Del av [research för 001-arbetssatt](../research.md).

**Beslut**:

1. Sessionen som tar sig an en issue är huvudagent. Den börjar med en dialog med ägaren om vad som
   ska byggas, vilka uppgifter som ingår i PR:en och vad som är oklart, och startar inget
   delmoment förrän ägaren har sagt ja.
2. Huvudagenten skriver de styrande dokumenten och dokumentationen och kör `git` och `gh pr`. Den
   skriver inte kod, tester, mallar, innehåll, skript eller konfiguration.
3. Delmomenten görs av subagenterna i `.claude/agents/`, i ordningen `utforskare`, `testskrivare`
   (commit med röda tester), `implementerare` (commit när `make check` är grön), `forgranskare` och
   `efterarbetare`. Rättelser går till den subagent som äger området.
4. Uppdragen pekar (task-id, `fil:rad`, ägarens beslut ordagrant) och återberättar inte specen.
   Svaren börjar med `Status:`. Ett svar som inte gör det, eller som säger `kunde inte …`, visas
   för ägaren och används inte.
   Undantag: återstår bara en ändring bland testfilerna, eller ett test för en gren, behålls
   arbetet och ändringen går till `testskrivare` (punkt 10). Svaret visas för ägaren, men
   huvudagenten väntar inte på ett nytt ja.
5. Rollernas områden hålls av hookarna `scripts/omradesskydd.py` och `scripts/subagentskydd.py`.
   Testfilerna är de som matchar mönstren i `.claude/omraden.json`, så att rollerna fungerar
   oavsett språk (testerna bredvid koden i Go, i egna filer i Rust, i `tests/` i Python).
   De är skyddsräcken mot misstag, inte en säkerhetsgräns. Varje hook har ett prov som försöker
   göra det förbjudna (`tests/unit/test_*skydd*.py`).
   Alla fem rollerna delar en tolk för kommandon i `Bash`, `dela_upp` i
   `scripts/kommandotolk.py`, så att gränsen gäller oavsett hur kommandot är skrivet: också
   efter skalord (`do`, `then`, `{`) och omslag (`env`, `xargs`, `timeout`), i `bash -c`, `eval`
   och `find -exec`. Förbuden är olika per roll. En heredoc med citerad avgränsare är text, om
   den inte går till ett skal. `| sh`, egna skript och kommandonamn i variabler är kända rester,
   och resten av dem står i docstringen i `scripts/subagentskydd.py` (ägarens beslut 2027-01-01,
   #79).
6. Korten på projektboarden skapas av `efterarbetare` efter skillen `boardkort`, som
   huvudagenten läser. Efterarbetaren får utöver de läsande `gh`-kommandona köra
   `gh issue create` (också med `--parent`), `gh project item-edit` och `gh issue edit`,
   men `gh issue edit` bara med flaggorna `--title`, `--body`, `--parent`, `--add-sub-issue`
   och `--repo` (med kortformerna `-t`, `-b` och `-R`). Övriga flaggor nekas, till exempel de
   som ändrar etiketter, ansvariga, milstolpar eller tar bort en förälder. Spec Kits
   `speckit.github.taskstoissues` används inte: det gör en issue per uppgift, medan boarden har
   ett kort per fas och user story och inte kopierar uppgifterna (ägarens beslut 2026-12-26,
   #13).
7. Det som ska göras framöver blir en issue när det inte ökar risken, annars en uppgift i
   `tasks.md`. I `tasks.md` står det som den pågående fasen behöver för att bli klar,
   tillfälliga lösningar, kvarlämnade varningar och mätningar av ett success criterion. Det som
   hör till en pågående fas som kan bli klar utan det är en sub-issue under fasens kort, och
   allt annat är en issue i inkorgen. Saknas `tasks.md`, eller pågår ingen fas, blir allt en
   issue. Uppstartslapparnas detaljer är sub-issues också när fasen behöver dem, så att
   uppstarten syns på boarden innan dess faser står i `tasks.md`. I en PR som bara gör en issue
   får subagenterna issuens nummer och de krav som ägaren har godkänt, i stället för task-id.
   Tabellen i `CLAUDE.md`, *Uppgift eller issue*, är
   kriteriet, och andra texter hänvisar dit (ägarens beslut 2026-12-29, #23).
8. Kraven i en issue hämtas innan specen skrivs, med Spec Kit-tillägget `issuekrav` som
   obligatorisk `before_specify`-hook (`optional: false`, utan `condition`, eftersom Spec Kit
   hoppar över en hook som har ett). Den läser issuen, kommentarerna, det överordnade kortet och
   sub-issues, visar kraven i en tabell och väntar på ägarens ja. Gäller issuen en befintlig spec
   avbryts `/speckit-specify` och `spec.md` ändras direkt. `spec.md` får `Källa: #n` och en tabell
   där varje krav pekar på ett FR eller scenario eller är struket av ägaren. Hooken är en
   instruktion till agenten, inte en teknisk spärr, och körs bara vid `/speckit-specify`. Regeln
   *Från issue till spec* i `CLAUDE.md` täcker resten. Ett prov fäller om hooken tas bort, stängs
   av, blir valfri eller får ett `condition` (ägarens beslut 2026-12-29, #41).
9. Innan huvudagenten föreslår en tolkning för ägaren kontrollerar den i koden att
   förutsättningen stämmer, eller väntar på `utforskare`. I DJ Piggvar fick ägaren bekräfta en
   rättelse i en innehållskälla som sajten inte läste från än, så frågan behövdes inte
   (Zappiamo-AB/dj-piggvar#171). Arbete som ägaren och sessionen kommer överens om utan task-id
   blir en uppgift eller issue innan sessionen slutar, så att nästa session hittar det (ägarens
   beslut 2027-01-01, #64).
10. Ett uppdrag ber aldrig en roll om något som rollens gränser förbjuder. Allt som matchar
    mönstren i `.claude/omraden.json` ändras av `testskrivare`, också innehåll, till exempel en
    ögonblicksbild under `tests/data/`. I DJ Piggvar fick `implementerare` i uppdrag att ändra en
    ögonblicksbild och skrev den med ett skalkommando, som hooken inte prövar
    (Zappiamo-AB/dj-piggvar#171). I #79 krävde en ny modul en rad i en lista i ett prov.
    `implementerare` svarade då `Status: kunde inte implementera`, och `testskrivare` lade till
    raden. Så ska det gå till (ägarens beslut 2027-01-01, #82).

**Motivering**: Dialogen och samordningen behöver en kontext som inte fylls av filer och
testkörningar. Ett test som skrivs av en agent och uppfylls av en annan prövar tolkningen av
specen, och testerna först syns som en egen commit.

En ändring i `tasks.md` kan krocka med avbockningen på `main` eller med en annan PR:s
uppgifts-id, och ger då en ombasering eller ett nytt id och en ny CI-körning. En issue krockar
aldrig i git. Det som bär risk står kvar i `tasks.md`, där `/speckit-analyze`, granskningarna
och framdriften läser det.

Inget av `specify`, `clarify`, `plan`, `tasks` och `analyze` i Spec Kit v1.5.1 hämtar en issue.
`specify` utgår från texten efter kommandot och fyller luckor med antaganden, så ett krav som
bara står i issuen kan saknas utan att något larmar.

**Alternativ som övervägdes**:

- *En session gör allt*: kontexten tappar det som ägaren och sessionen kom överens om, och samma
  tolkning av specen styr både test och kod.
- *Subagenter som bara läser*: prövat först i DJ Piggvar. Det gav inga två läsningar av specen.
- *`implementerare` får skriva i `tests/data/`*: testerna läser sina förväntade värden där, så
  rollen skulle kunna ändra facit för sin egen kod.
- *Allt som skjuts upp i `tasks.md`*: fler konflikter och omkörningar i CI utan minskad risk.
- *Alla nya detaljer i en fas som sub-issues*: framdriften räknar bara `tasks.md`, så fasen ser
  klar ut för tidigt.
- *Bara en regel i `CLAUDE.md`*: den glöms lättare än ett steg som `/speckit-specify` självt kör.
- *Valfri hook*: Spec Kit visar den då bara som ett förslag.
