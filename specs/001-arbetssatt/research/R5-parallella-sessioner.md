# R5. Parallella sessioner och löpnummer

Del av [research för 001-arbetssatt](../research.md).

**Beslut**:

1. Varje session arbetar i en egen worktree under en gemensam katalog och i ett eget filområde.
2. Bocka inte av i `tasks.md` i PR:en. Skriv `Klara uppgifter: T001, T002` i beskrivningen, så
   bockar CI av efter merge (`.github/workflows/bocka-av.yml`). Samma arbetsflöde skriver
   framdriften i fasernas issues och på boarden.
3. Alla löpnummer (uppgifter, beslut, krav, scenarier) tas från ett gemensamt
   reservationsverktyg som räknar med alla specar, och en CI-kontroll fäller dubbletter i öppna
   PR:er. Uppgifts-id tas med `python3 scripts/uppgifter.py nasta`, som räknar med `main`,
   öppna PR:er och alla lokala worktrees. `scripts/konflikter.py` märker en PR med etiketten
   `konflikt` när den tar ett id som redan finns på `main`. Beslut, krav och scenarier har
   ännu inget verktyg och numreras för hand efter samma kontroll.
4. En uppgift markeras som pågående (assignee eller rad i `tasks.md`) innan arbetet börjar, och
   sessionen kontrollerar öppna grenar och PR:er efter sina id.
5. Ett beslut per fil, med ett index. Filer som många sessioner skriver i delas upp så att två
   PR:er inte ändrar samma rad.

**Motivering**: I DJ Piggvar byggde två sessioner samma uppgift, tog samma beslutsnummer och
stoppade CI med konflikter i en delad framdriftsfil.

**Alternativ som övervägdes**:

- *Avbockning i PR:en*: gav konflikter mellan parallella PR:er.
- *En gemensam research.md*: varje nytt beslut ändrade samma rader.
