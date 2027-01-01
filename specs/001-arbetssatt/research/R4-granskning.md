# R4. Förgranskning och agentgranskning med frisk kontext

Del av [research för 001-arbetssatt](../research.md).

**Beslut**:

1. PR:en öppnas som utkast. När kontrollerna är klara förgranskar `forgranskare` den, med bara
   PR-numret som uppdrag. Fynden rättas av subagenterna och står i PR-beskrivningens avsnitt
   *Förgranskning*. PR:er som bara ändrar `specs/`, `docs/`, `CLAUDE.md`, `README.md` och
   `.specify/memory/constitution.md` förgranskas inte (ägarens beslut 2026-12-22).
2. Varje PR granskas av en agent med frisk kontext enligt `.claude/skills/granska-pr/SKILL.md`, i
   CI eller i en ny session, aldrig i sessionen som skrev PR:en. Ny granskning begärs med etiketten
   `granska-igen`.
3. *Blockerande* och *Bör åtgärdas* rättas i PR:en. *Förslag* om dokumentation och formalia rättas
   också i samma PR. *Förslag* som ändrar beteende eller går utanför PR:ens uppgifter blir en
   uppgift eller issue enligt `CLAUDE.md`, *Uppgift eller issue*, eller avböjs.
4. Sessionen som skrev PR:en slutför granskningsrundan själv och postar en kommentar *Rättelser
   efter agentgranskningen av <sha>*, även när inget behövde rättas. Först därefter säger den att
   PR:en kan mergas.
5. En PR som ändrar granskningsflödet räknas inte som granskad av CI, också när granskaren har
   körts, eftersom arbetsflödet tas från PR:en. Den görs liten och granskas manuellt.
6. Granskaren i CI publicerar inget själv. Den lämnar sin granskning till ett eget jobb utan AI, som
   publicerar den med ett skript från `main` (R9 punkt 7, #78).

**Motivering**: En granskare som inte skrev koden läser den som den är. Förgranskningen gör att
granskningen i CI sällan hittar något nytt, och en kommentar per runda gör att ägaren ser vad
som hände med varje fynd.

**Alternativ som övervägdes**:

- *Formuleringsförslag samlas till en senare PR*: den senare PR:en blev sällan av.
- *Publiceringen som ett steg i granskarens jobb*: rättigheterna gäller hela jobbet, så granskaren
  hade haft kvar skrivrätten. Med två jobb räcker läsrätt.
- *Granskning i samma session*: sessionen granskar sin egen tolkning.
