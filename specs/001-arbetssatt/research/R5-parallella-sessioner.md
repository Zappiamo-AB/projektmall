# R5. Parallella sessioner och löpnummer

Del av [research för 001-arbetssatt](../research.md).

**Beslut**:

1. Varje session arbetar i en egen worktree under en gemensam katalog och i ett eget filområde.
2. Bocka inte av i `tasks.md` i PR:en. Skriv `Klara uppgifter: T001, T002` i beskrivningen, så
   bockar CI av efter merge. [PROJEKT: arbetsflödet för avbockning kommer i en senare version
   av mallen.]
3. Alla löpnummer (uppgifter, beslut, krav, scenarier) tas från ett gemensamt
   reservationsverktyg som räknar med alla specar, och en CI-kontroll fäller dubbletter i öppna
   PR:er. [PROJEKT: verktyget, t.ex. `scripts/uppgifter.py nasta`, som kommer i en senare
   version av mallen.]
4. En uppgift markeras som pågående (assignee eller rad i `tasks.md`) innan arbetet börjar, och
   sessionen kontrollerar öppna grenar och PR:er efter sina id.
5. Ett beslut per fil, med ett index. Filer som många sessioner skriver i delas upp så att två
   PR:er inte ändrar samma rad.

**Motivering**: I DJ Piggvar byggde två sessioner samma uppgift, tog samma beslutsnummer och
stoppade CI med konflikter i en delad framdriftsfil.

**Alternativ som övervägdes**:

- *Avbockning i PR:en*: gav konflikter mellan parallella PR:er.
- *En gemensam research.md*: varje nytt beslut ändrade samma rader.
