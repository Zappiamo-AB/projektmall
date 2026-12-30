---
name: "boardkort"
description: "Vilka kort projektboarden ska ha och hur de skapas: uppstartslappar per område med detaljerna som sub-issues, kort per user story efter /speckit-specify och fas-kort efter /speckit-tasks (beslut R3 punkt 6). Läs den innan du ger efterarbetaren uppdraget Fas-kort."
---

# Korten på projektboarden

Reglerna för boarden står i `CLAUDE.md`, avsnittet *Projektboarden*, och behörigheten i
`specs/001-arbetssatt/research/R3-huvudagent-och-subagenter.md`, punkt 6. Den här skillen säger
vilka kort du ska ta fram och hur. Du skriver titlar och texter. `efterarbetare` skapar korten
med uppdraget `Fas-kort för <spec>`.

Repot äger innehållet. Ett kort pekar på avsnitt i `spec.md` och `tasks.md` och kopierar inte
user stories, scenarier eller uppgifter. Därför används inte Spec Kits
`speckit.github.taskstoissues`, som gör en issue per uppgift.

## När

| Tillfälle | Kort |
|---|---|
| Uppstart i ett nytt projekt | Uppstartslappar per område, och korten för produktens första spec |
| Efter `/speckit-specify` | Ett kort per user story |
| Efter `/speckit-tasks` | Fas-kort för faserna utan user story, och avsnittet i varje korts text |

## Uppstart

Boarden ska från början visa vad som ska byggas, inte bara uppstart och teknisk skuld.

1. Kör `/speckit-specify #n` på produktens behov när uppstartslapparna skapas, så att
   `[002] US1: …` står på boarden bredvid uppstarten. Arbetssättet är spec 001.
2. Gör ett fåtal uppstartslappar, en per område, i stället för en issue per detalj. Förval:

   | Lapp | Detaljer ur `docs/uppstartschecklista.md` |
   |---|---|
   | `Uppstart: drift och CI-driftsättning` | molnkonto, OIDC, drift utan nyckelfiler, testmiljö, röktest, CI-tider och cache |
   | `Uppstart: beroenden och repohygien` | säkerhetsbaslinje, Dependabot, låsta beroenden, ruleset, hemligheter och rotation |
   | `Uppstart: boarden och arbetssättet` | boarden och dess fält, etiketterna, agentgranskningen, avbockningen, grindarna, CodeScene |
   | `Uppstart: fakturering och budgetlarm` | kostnadsmål, budgetlarm, AI-budget |

   Slå ihop eller dela områden efter projektet, men håll dem få.
3. Varje detalj som återstår blir en sub-issue under sin lapp. Detaljer som redan är klara
   bockas av i checklistan och blir ingen issue.
4. Varje område får en egen fas i `specs/001-arbetssatt/tasks.md`, till exempel
   `## Phase 9: Uppstart, drift och CI-driftsättning` och
   `## Phase 10: Uppstart, beroenden och repohygien`. Två lappar pekar aldrig på samma fas,
   eftersom avbockningen räknar framdriften per avsnitt och båda då skulle visa samma siffror.
5. När områdets fas står i `tasks.md` byter lappen titel från `Uppstart: <område>` till
   `[001] Fas N: Uppstart, <område>`, med samma `<område>`, och texten får raden
   `Uppgifterna står i avsnittet "Phase N: Uppstart, <område>"` med rubriken ordagrant som i
   `tasks.md`. Först då hittar avbockningen avsnittet. Före det har lappen ingen `[001]` i
   titeln.

## Kort per user story och fas

- Efter `/speckit-specify`: ett kort per user story, `[NNN] US1: <titel>`, med länk till
  storyns avsnitt i `spec.md`, Status *Specify* och Prioritet från specen (P1, P2 …).
- Efter `/speckit-tasks`: storyns kort får raden `Uppgifterna står i avsnittet "Phase N: …"`
  för fasen med storyns uppgifter. Faserna utan user story (till exempel Setup, Foundational
  och Polish) får egna kort, `[NNN] Fas N: <namn>`, med samma rad. Gör inget kort för en fas
  som redan har ett genom sin user story.
- Uppgifterna blir inga issues. De bockas av i `tasks.md` efter merge.

## Sub-issues

- En sub-issue ligger kvar öppen under kortet tills detaljen är klar. Den stängs av PR:en som
  gör den (`Closes #n`), eller för hand när detaljen inte kräver någon PR.
- Kortet stängs när fasen är klar, inte när sub-issues är stängda.
- En ny detalj under en pågående fas läggs direkt som sub-issue under fasens kort, inte i
  inkorgen, om fasen kan bli klar utan den. Behövs den för att fasen ska bli klar är den en
  uppgift i `tasks.md`, där framdriften räknas (`CLAUDE.md`, *Uppgift eller issue*).
  Uppstartslapparnas detaljer är undantaget: de är sub-issues i båda fallen.

## Uppdraget till efterarbetaren

1. Kontrollera att korten inte redan finns:
   `gh issue list --state all --search '<titel>' --json number,state`. Läs träffarna med
   `python3 scripts/betrodd_text.py issue <n>` (beslut R9).
2. Skicka `Fas-kort för <spec>` med, för varje kort:
   - titel och text, eller nummer på en befintlig issue och dess nya titel och text,
   - Status, Spec och Prioritet,
   - sub-issues: titel och text för nya, nummer för befintliga.
3. Börja inte en titel eller text med `-`, till exempel med en punktlista. Efterarbetarens
   hook nekar ett värde som börjar med `-`.
4. Läs svaret och kontrollera på boarden att korten och deras sub-issues finns.
