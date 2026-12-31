---
name: "autonom-session"
description: "Stegen för huvudagenten när den startar en autonom session och är dess motpart: start, bevakning, frågor och svar, dialogen i PR:en, förgranskning och gh pr ready (beslut R6). Läs den innan du kör agent/start.sh."
---

# Huvudagenten som motpart till en autonom session

Besluten står i `specs/001-arbetssatt/research/R6-autonoma-sessioner.md` och i `CLAUDE.md`
under *Ägarens önskemål*. Hur sessionen själv fungerar och `<namn>` står i `docs/autonomt.md`.
Den här skillen säger i vilken ordning du gör saker. Den upprepar inte reglerna.

## 1. Före starten

- Kontrollera att uppgiften får göras autonomt (stoppreglerna i `CLAUDE.md`). Alla roller
  får startas i sessionen.
- Skapa worktreen själv, eller ta över en som ingen annan session använder. En staplad gren
  skapas med `git worktree add -b <ny> <worktree> origin/<bas>`, och sedan pekas
  uppströmsgrenen om till `origin/<ny>` (`git branch -u origin/<ny>` efter första pushen),
  annars pushar sessionen till basgrenen.
- Gör det sandlådan inte kan före starten: ombasering på `main`, konflikter och
  installation av beroenden om sessionen ska köra `make check` (`docs/autonomt.md`, *Så
  slutar en session*).
- Skriv uppdraget med task-id och `fil:rad`, som för en subagent. Skriv inte av belopp,
  texter eller scenarier. Skriv in det sandlådan saknar: webbläsare, CodeScene och
  `gh pr checks`. Sessionen kör `make check` och läser inte CI själv.

## 2. Starten

- Kör skriptet i klonen, aldrig i en worktree:
  `~/.local/share/<namn>-agent/regler/agent/start.sh <worktree> -p "<uppdraget>"`, i
  bakgrunden med utskriften till en fil i scratchpaden.
- Förvalet är Touch ID i 1Password. Säg till ägaren att frågan kommer. Start utan
  1Password (`--tjanstekonto-ur-miljon`, `docs/autonomt.md`, *Utan Touch ID*) bara när en
  människa uttryckligen har bett om det, och bara för den starten.
- Läs utskriften direkt efter starten, och igen tills en rad börjar med `start: session` eller
  kommandot har avslutats. Säg till ägaren om det avslutas utan raden. Frågan om Touch ID kan få
  timeout, och då startar ingen session. Med ett tjänstekonto kommer frågan före raden. Utan
  tjänstekonto kan den komma efter, så kontrollera då också att kommandot fortfarande körs och
  att utskriften inte har `Not logged in`.
- Starta aldrig två sessioner samtidigt. Starten tar ett lås i klonen.

## 3. Bevakningen

- Följ revisionsspåret i sessionens katalog,
  `~/.local/share/<namn>-agent/hem/<session>/revisionsspar.jsonl`. Läs nekade anrop och
  frågor med `grep '"beslut": "nekat"'` och `grep '"fraga"'`, inte hela filen.
- Sessionen slutar på ett av tre sätt (`docs/autonomt.md`, *Så slutar en session*): grön,
  med en fråga eller när tiden är slut. Läs sista svaret i utskriften och PR:en
  (`python3 scripts/betrodd_text.py pr <n>`) när bakgrundskommandot är klart.
- Kör det sessionen inte kan köra: `gh pr checks`, end-to-end i webbläsaren och
  `code_health_review` på de ändrade filerna. Felen skickas ordagrant i nästa uppdrag.

## 4. Frågor

En fråga går till ägaren när den rör något av de fyra områdena: säkerhet, krav,
arbetssättet eller avvikelser från constitution (beslut R6). Stoppreglerna i `CLAUDE.md`
går alltid till ägaren: en skyddad fil, en otydlig spec, ett nytt beroende, något som kostar
pengar eller rör molnet och ett acceptanstest som måste ändras. Är du osäker går frågan till
ägaren.

Resten svarar du på själv: formalia, dokumentation, miljön och val inom uppgiften som
specen inte styr. Svaret ges i en ny start på samma gren, med frågan och svaret ordagrant i
uppdraget.

## 5. Dialogen i PR:en

PR-beskrivningen får avsnittet *Dialog med den autonoma sessionen*, med en punkt per fråga:
frågan ordagrant, vem som svarade (huvudagenten eller ägaren), svaret och skälet. Skriv det
efter varje svar, inte i efterhand.

## 6. Förgranskning och klar

- Sessionen öppnar själv utkastet, så att appen står som författare. Öppna det inte åt den:
  GitHub låter inte ägaren godkänna sin egen PR, och *Ägarens godkännande* blir då röd utan att
  ägaren kan göra den grön. Säger kontrollen att ägaren inte kan godkänna sin egen PR: be ägaren
  om ja till att stänga PR:en, och låt en ny session på samma gren öppna en ny.
- När sessionen har slutat grön och utkastets kontroller i CI är klara startar du
  `forgranskare` med bara PR-numret, utan att fråga ägaren först.
- Fynd i kod och tester rättas i en ny autonom session med fynden ordagrant i uppdraget.
  Styrande dokument och PR-beskrivningen rättar du själv.
- Skriv avsnittet *Förgranskning* och markera PR:en som klar med `gh pr ready`. Sedan gäller
  agentgranskningen i CI som för andra PR:er (`CLAUDE.md`, *Varje PR granskas*).

## 7. Efteråt

Skriv i R6 vad som fungerade och vad som inte gjorde det, om det är första gången skillen
används eller något nytt hände.
