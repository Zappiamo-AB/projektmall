# R5. Parallella sessioner och löpnummer

Del av [research för 001-arbetssatt](../research.md).

**Beslut**:

1. Varje session arbetar i en egen worktree under en gemensam katalog och i ett eget filområde.
2. Bocka inte av i `tasks.md` i PR:en. Skriv `Klara uppgifter: T001, T002` i beskrivningen, så
   bockar CI av efter merge (`.github/workflows/bocka-av.yml`). Samma arbetsflöde skriver
   framdriften i fasernas issues och på boarden. Rubriken får stå i fetstil, med kolonet
   innanför eller utanför (`**Klara uppgifter:**` och `**Klara uppgifter**:`). En rad som
   börjar med orden i en annan form, till exempel i en lista eller utan kolon, bockas inte av
   utan ger en varning i körningen, och jobbet förblir grönt (issue #52). Text i en
   HTML-kommentar räknas inte, inte heller när kommentaren går över flera rader. En `<!--` som
   inte stängs döljer vid avbockningen bara resten av sin rad (issue #69).
3. Alla löpnummer (uppgifter, beslut, krav, scenarier) tas från ett gemensamt
   reservationsverktyg som räknar med alla specar, och en CI-kontroll fäller dubbletter i öppna
   PR:er. Uppgifts-id tas med `python3 scripts/uppgifter.py nasta`, som räknar med `main`,
   öppna PR:er och alla lokala worktrees. `scripts/konflikter.py` märker en PR med etiketten
   `konflikt` när den tar ett id som redan finns på `main`. Beslutens nummer tas på samma sätt
   med `python3 scripts/uppgifter.py nasta-research`. `kontrollera-research` fallerar när två
   beslut i `specs/*/research/` har samma nummer, och den körs med enhetstesterna i CI.
   `konflikter.py` märker också en PR vars nya beslut tar ett nummer som finns på `main`. Ett
   beslut som byter namn och behåller sitt nummer är ingen krock. Krav och scenarier numreras
   inom en spec och en user story. Där ger två sessioner som tar samma nummer en textkonflikt
   i `spec.md`, så de behöver inget eget verktyg (ägarens beslut 2026-12-22: "Beslut, krav
   täcks av git").
4. En uppgift markeras som pågående (assignee eller rad i `tasks.md`) innan arbetet börjar, och
   sessionen kontrollerar öppna grenar och PR:er efter sina id.
5. Ett beslut per fil, med ett index. Filer som många sessioner skriver i delas upp så att två
   PR:er inte ändrar samma rad.

**Motivering**: I DJ Piggvar byggde två sessioner samma uppgift, tog samma beslutsnummer och
stoppade CI med konflikter i en delad framdriftsfil.

**Alternativ som övervägdes**:

- *Avbockning i PR:en*: gav konflikter mellan parallella PR:er.
- *En gemensam research.md*: varje nytt beslut ändrade samma rader.
