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
5. Rollernas områden hålls av hookarna `scripts/omradesskydd.py` och `scripts/subagentskydd.py`.
   Testfilerna är de som matchar mönstren i `.claude/omraden.json`, så att rollerna fungerar
   oavsett språk (testerna bredvid koden i Go, i egna filer i Rust, i `tests/` i Python).
   De är skyddsräcken mot misstag, inte en säkerhetsgräns. Varje hook har ett prov som försöker
   göra det förbjudna (`tests/unit/test_*skydd*.py`).
6. Korten på projektboarden skapas av `efterarbetare` efter skillen `boardkort`, som
   huvudagenten läser. Efterarbetaren får utöver de läsande `gh`-kommandona köra
   `gh issue create` (också med `--parent`), `gh project item-edit` och `gh issue edit`,
   men `gh issue edit` bara med flaggorna `--title`, `--body`, `--parent`, `--add-sub-issue`
   och `--repo` (med kortformerna `-t`, `-b` och `-R`). Övriga flaggor nekas, till exempel de
   som ändrar etiketter, ansvariga, milstolpar eller tar bort en förälder. Spec Kits
   `speckit.github.taskstoissues` används inte: det gör en issue per uppgift, medan boarden har
   ett kort per fas och user story och inte kopierar uppgifterna (ägarens beslut 2026-12-26,
   #13).

**Motivering**: Dialogen och samordningen behöver en kontext som inte fylls av filer och
testkörningar. Ett test som skrivs av en agent och uppfylls av en annan prövar tolkningen av
specen, och testerna först syns som en egen commit.

**Alternativ som övervägdes**:

- *En session gör allt*: kontexten tappar det som ägaren och sessionen kom överens om, och samma
  tolkning av specen styr både test och kod.
- *Subagenter som bara läser*: prövat först i DJ Piggvar. Det gav inga två läsningar av specen.
