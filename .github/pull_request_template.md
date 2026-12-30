## Vad och varför

<!-- En eller två meningar. Vilket problem löser PR:en? -->

**Tasks:** <!-- T001, T002. Utelämnas när PR:en bara gör en issue -->
**Klara uppgifter:** <!-- T001 (CI bockar av i tasks.md efter merge) -->
**Spec:** <!-- specs/<nr>-<namn>/spec.md, berörda US/FR/SC -->
**Issue:** <!-- Refs #n, eller Closes #n när PR:en gör fasen eller issuen klar -->

## Bevis per acceptansscenario

<!-- En rad per scenario som PR:en uppfyller. Bilden kommer från testets bevis-skärmbild. -->

| Scenario | Test | Bevis |
|----------|------|-------|
| US1-S1 | `test_us1_s1_…` | ![us1_s1](länk) |

## Skärmbilder före och efter

<!-- Dator (1 440 px) och mobil (390 px). Granskningsjobbet fyller i detta automatiskt när det finns.
     Hoppa över avsnittet om PR:en bara ändrar specar, dokument, infrastruktur eller tester utanför webbläsaren. -->

| Sida | Före | Efter |
|------|------|-------|
| | | |

## Täckning och arkitektur

<!-- Fylls i av CI: täckning per testnivå och arkitekturmått, med skillnaden mot main. -->

## Delmoment

<!-- En rad per subagent: statusraden och commiten. -->

## Förgranskning

<!-- Förgranskarens fynd och vad som rättades eller avböjdes. Utelämnas för PR:er som bara ändrar specs/, docs/ och CLAUDE.md. -->

## Agentgranskningen

<!-- Bedömningen, fynden och vad som rättades, med hänvisning till kommentaren "Rättelser efter agentgranskningen av <sha>". Formuleringar och dokumentation rättas i den här PR:en. -->

## Granskningsflödet

- [ ] Ändrar PR:en granskningsarbetsflödet? Då räknas granskningen i CI inte, och en manuell granskning behövs.

## Kontroller

- [ ] CI är grön (lint, typkontroll, arkitektur, tester)
- [ ] CodeScene: full kodhälsogranskning, inget sänkt betyg i ändrade filer
- [ ] Mobilvyn kontrollerad (om PR:en ändrar det som syns)
- [ ] Agentgranskningens fynd åtgärdade
- [ ] Minst ett acceptansscenario fungerar hela vägen efter merge
- [ ] Tester som var gröna direkt har visats röda mot den gamla koden
- [ ] Inga sårbarhetsdetaljer i PR-text eller commit-meddelanden
- [ ] Inget halvfärdigt når användarna efter merge (för en webbplats: inga platshållare eller döda länkar)
- [ ] Nya begrepp finns i `docs/doman/ordlista.md`
- [ ] Tillfälliga lösningar har en uppgift i `tasks.md` (en issue om repot saknar `tasks.md` eller ingen fas pågår)
- [ ] Engångssteg är loggade i `docs/drift.md`
- [ ] Ändring i constitution: versionen höjd och Sync Impact Report uppdaterad
