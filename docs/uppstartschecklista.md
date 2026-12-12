# Uppstartschecklista

Bocka av och skriv datum. Manuella och externa steg sorteras efter ledtid och loggas i `docs/drift.md`.

## A. Innan repot skapas

- [ ] GitHub-organisation och ägarkonto bestämda
- [ ] Git-identitet per katalog (`includeIf` i gitconfig) och rätt SSH-nyckel
- [ ] `gh` inloggad med rättigheten `workflow`
- [ ] Molnkonto och region valda. Plattformens begränsningar (regioner, policyer) lästa och noterade
- [ ] Domän och DNS-leverantör kända. DNS-poster läggs in innan adressen provas första gången

## B. Första frågerundan till specen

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
