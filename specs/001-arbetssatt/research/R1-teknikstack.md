# R1. Teknikstacken väljs efter domänen ([PROJEKT: datum])

Del av [research för 001-arbetssatt](../research.md).

**Bakgrund**: Språk och molnmiljö ska väljas efter domänen och kraven, inte av vana. Valet görs i
en inledande fas där ägaren och agenten diskuterar stacken, innan domänens spec skrivs.

**Frågor att besvara**:

- Ska samma logik köras på flera ställen, till exempel i webbläsaren och på servern? Då talar
  mycket för samma språk överallt.
- Vilka krav finns på svarstid, kall start och körtid (tjänst, jobb, kommandoradsverktyg)?
- Vilka tjänster behövs (mejl, lagring, CMS, inloggning, språkmodell), och vilka moln har dem?
  Går de att nå utan lagrade nycklar?
- Hur mycket trafik eller data väntas, och vad kostar det när gratisnivåerna har tagit slut?
- Hur väl kan ägaren och granskarna läsa språket, och vilka mål har ägaren med att lära sig?
- Hur väl stödjer verktygen språket: testverktyg, arkitekturkontroll, CodeScene, infrastruktur
  som kod och molnets SDK?

**Beslut**: [PROJEKT: språk för domänkoden, moln och region, med skälen.]

Domänkodens språk är skilt från arbetssättets verktyg. Hookar och annan infrastruktur för
arbetssättet är skrivna i Python med bara standardbiblioteket och kräver `python3` på maskinen,
oavsett domänkodens språk. `Makefile` är det gemensamma gränssnittet (`install`, `check`, `test`,
`e2e`).

**Alternativ som övervägdes**: [PROJEKT: de språk och moln som valdes bort, och varför.]

*Erfarenhet från DJ Piggvar*: Python och AWS valdes. TypeScript hade troligen gett något mer
framdrift, eftersom prislogiken var gemensam för webbläsare och server. AWS var ett rimligt val.
