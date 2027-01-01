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
6. Arbetsflödet *Kontrollera main* (`.github/workflows/kontrollera-main.yml`) kör
   `python3 -I scripts/kontrollera_main.py` efter varje push till `main` och en gång per dygn. Det
   har bara läsrätt (`contents: read` och `pull-requests: read`), och skriptet använder bara
   standardbiblioteket.
   - **Commitarna**: skriptet följer den första föräldern bakåt från `main` och räknar filerna mot
     den, i rotcommiten mot ett tomt träd. Ett namnbyte räknas som både det gamla och det nya
     namnet.
   - **Utan PR**: en commit som inte är mergen av en PR får bara ändra det *Bocka av* skriver:
     `specs/*/tasks.md`, där `*` är ett enda led, och `docs/matt/historik.json`.
   - **Mergen av en PR**: PR:en är mergad (`merged_at`) mot `main` (`base.ref`), har commiten som
     `merge_commit_sha` och har den inte som sin egen senaste commit (`head.sha`). Commiten är
     också verifierad (`verification.verified`) med `web-flow` som committer.
   - **Urvalet**: de 50 senaste commitarna som ändrar någon annan fil än de två. GitHubs API
     frågas bara om dem. Commits som bara ändrar de två räknas inte, så de kan inte skjuta ut en
     otillåten commit ur urvalet. Commitens datum används inte, eftersom det kan bakdateras.
   - **Startpunkten**: repo-variabeln `KONTROLLERA_MAIN_FRAN` har en commits fullständiga SHA, 40
     tecken. Den commiten och allt före den kontrolleras inte. Är variabeln tom börjar
     kontrollen vid rotcommiten.
   - **Utfallet**: 0 när inget otillåtet hittas. 1 vid en otillåten commit, och varje sådan skrivs
     ut med sin SHA och filerna. 2 när kontrollen inte gick att göra: startpunkten har fel form
     eller finns inte i kedjan av första föräldrar från `main`, eller git eller API:t gav fel.
     Otillåtna commits som redan har hittats skrivs ut också då. Ett filnamn skrivs så att det
     inte kan ge en egen rad eller ett kommando till Actions.

**Motivering**: I DJ Piggvar byggde två sessioner samma uppgift, tog samma beslutsnummer och
stoppade CI med konflikter i en delad framdriftsfil.

Rulesetet `main` släpper förbi deploy-nycklar för avbockningens skull, så den som har nyckeln kan
pusha vad som helst till `main`. *Kontrollera main* upptäcker en sådan commit men hindrar den inte
(ägarens beslut 2027-01-01, #58). En push kan också ändra skriptet eller arbetsflödet, och då
säger kontrollen inget om den. Den fångar alltså misstag och den som inte döljer sina spår. En
push med `[skip ci]` startar ingen körning, så den kontrolleras av nästa körning. I ett publikt
repo stänger GitHub av körningen på schema efter 60 dagar utan aktivitet
(docs.github.com, *Events that trigger workflows*).

Signaturen visar att GitHub skapade commiten, inte hur den kom till `main`. Redigerar någon en fil
i webben i en fork är också den commiten signerad. Pushas den direkt är den PR:ens egen senaste
commit, och därför prövas `head.sha`. Commitar från *Rebase and merge* signeras inte av GitHub
(docs.github.com, *About commit signature verification*) och ger rött.

En känd begränsning är GitHubs provmerge för en öppen PR (`refs/pull/<n>/merge`). Den är också
signerad av GitHub och är en annan commit än PR:ens senaste. Pushas den direkt till `main`, och
GitHub då räknar PR:en som mergad med den commiten, blir kontrollen grön fast rulesetets krav inte
har prövats. Hur GitHub sätter fälten i det läget är inte prövat.

Startpunkten finns eftersom ett nytt repos första commits pushas direkt, innan rulesetet finns. Den
står i en variabel och inte i en fil, eftersom den som pushar med nyckeln annars kunde flytta den.
Ägaren flyttar fram den efter att ha granskat en avvikelse, och då blir kontrollen grön igen. Ett rött
utfall ligger annars kvar så länge commiten är bland de 50 i urvalet. Efter 50 nya PR-merger
försvinner det, också om ingen har granskat commiten.

Förlagan i DJ Piggvar går igenom de 100 senaste commitarna av alla slag. Där kan commits som bara
ändrar `tasks.md` skjuta ut en otillåten commit mellan två körningar.

**Alternativ som övervägdes**:

- *Avbockning i PR:en*: gav konflikter mellan parallella PR:er.
- *En gemensam research.md*: varje nytt beslut ändrade samma rader.
- *Startpunkt vid den första PR-mergen, utan variabel*: en fristående historik som tas in med en
  mergecommit har ingen PR-merge före sig och skulle då räknas som uppstarten.
- *Startpunkten i en fil i repot*: en push med deploy-nyckeln kan flytta den.
