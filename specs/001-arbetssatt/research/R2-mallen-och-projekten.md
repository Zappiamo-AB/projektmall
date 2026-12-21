# R2. Mallen och projekten

Del av [research för 001-arbetssatt](../research.md).

**Beslut**:

1. Projektet startar från `Zappiamo-AB/projektmall` och kopierar mallens filer. Kopiorna är
   projektets egna och ändras här.
2. Det finns inget masterprojekt och ingen automatisk synk. Projektet tar själv initiativ till att
   pröva nyheter i mallen och tar in det som passar, i en egen PR.
3. Nya lärdomar skrivs först i `MASTER_LärdomarMjukvaruutveckling` och förs sedan in i mallen.

**Motivering**: Projekten skiljer sig i språk, moln och domän. En synk skulle antingen skriva över
projektens anpassningar eller kräva att mallen känner till dem.

**Alternativ som övervägdes**:

- *Mallen som master med automatisk synk*: avböjt av ägaren 2026-12-21. Varje projekt bestämmer
  själv.
- *Ett Claude Code-plugin*: avböjt av ägaren 2026-12-21. Filer i mallrepot är enklare att läsa,
  ändra och granska i samma PR som koden.
