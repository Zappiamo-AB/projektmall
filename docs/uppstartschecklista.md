# Uppstartschecklista

Bocka av och skriv datum. Manuella och externa steg sorteras efter ledtid och loggas i `docs/drift.md`.

## A. Innan repot skapas

- [ ] GitHub-organisation och ägarkonto bestämda
- [ ] Git-identitet per katalog (`includeIf` i gitconfig) och rätt SSH-nyckel
- [ ] `gh` inloggad med rättigheten `workflow`
- [ ] Molnkonto och region valda. Plattformens begränsningar (regioner, policyer) lästa och noterade
- [ ] Domän och DNS-leverantör kända. DNS-poster läggs in innan adressen provas första gången
- [ ] Ansökningar med handläggningstid inskickade (t.ex. produktionsåtkomst för mejl)
- [ ] AI-budget: abonnemangets tak, hur många parallella sessioner och om CI-granskningen delar taket

## B. Första frågerundan till specen

- [ ] Teknikstack vald utifrån domänen: samma logik i webbläsare och server? kall start? tjänster? kostnad?
- [ ] Arbetssättet i en egen spec, skild från domänens
- [ ] Vem redigerar innehållet, hur ofta, och behövs CMS eller admin?
- [ ] Juridik: juridisk person, integritet, personuppgiftsbiträden, villkor, moms
- [ ] Miljöer: local, test, prod, och hur test skiljer sig från prod
- [ ] Kostnadsmål per månad
- [ ] Vilka liknande system ska benchmarkas, och vem ska läsa benchmarken?
- [ ] Bildpolicy, om sajten har bilder
- [ ] Designsystem: finns det, och vad är master? Stäm av mot specens flöde innan komponenter byggs

## C. Setup innan första implementation

- [ ] Constitution anpassad från mallen och godkänd
- [ ] Grenskydd på `main` (PR och grön CI, även för administratörer)
- [ ] Automatisk borttagning av grenar efter merge
- [ ] CodeScene kopplat, MCP installerad och sessionen omstartad
- [ ] Budgetlarm skapat
- [ ] CI-driftsättning och OIDC provade med en tom ändring
- [ ] Testmiljö planerad (senast när riktiga personuppgifter eller mejl kommer in)
- [ ] Arkitekturkontroll i CI med ett test som visar att den fångar brott
- [ ] Granskningsjobb för PR-bilder med `paths-ignore`
- [ ] Agentgranskning med frisk kontext efter CI, med etikett för att begära ny granskning
- [ ] CI bockar av "Klara uppgifter" i `tasks.md` efter merge; squash som standard
- [ ] `.claude/settings.json` med läsande kommandon och projektets verktyg tillåtna (inte python3/node)
- [ ] Låsta beroenden; `make check` går att köra i en ny worktree
- [ ] E2E-tester i mobil viewport
- [ ] CI-tider mätta och cache för tunga steg
- [ ] Framdriftsvy i det verktyg ägaren tittar i
- [ ] Ett beslut per fil (research/ med index) och task-id från en gemensam källa
- [ ] Arkitekturgrind med baslinje (cykler, dubbletter, filer som ändras ihop)
- [ ] Täckning på alla testnivåer och scenariomärkning av tester
- [ ] Tidsgräns på varje testkommando
- [ ] Alla worktrees under en gemensam katalog som sessionerna har behörighet till
- [ ] Ägarens skal och operativsystem i CLAUDE.md
- [ ] Röktest i testmiljön genom hela kedjan, och provmejl till varje mottagaradress
- [ ] Plan för demo med riktiga användare efter första storyn
