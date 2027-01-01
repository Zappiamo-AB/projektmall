# R7. Publika repon som förval

Del av [research för 001-arbetssatt](../research.md).

**Beslut**:

1. Ett nytt projekt skapas som publikt repo (`gh repo create --public`). Ett privat repo kräver
   ett skäl som står i projektets R1, eftersom det kostar mer (punkten *Motivering*).
2. Repot innehåller bara kod, specar, dokumentation och påhittade testdata. Riktiga
   personuppgifter, användarnas data, utdrag ur produktionen, loggar och körplaner ligger i
   molnet eller i Drive, aldrig i git, i en issue eller i en PR.
3. Miljöns identifierare (molnprojekt, tjänstekonton, mapp- och resurs-id) står i variabler,
   i miljöhemligheter eller i molnets konfiguration, inte i koden. De ger ingen åtkomst i
   sig, men repot behöver inte visa dem. En identifierare som ett arbetsflöde använder är en
   miljöhemlighet, så att GitHub maskerar den i den publika loggen. GitHub maskerar hemligheter
   men inte variabler. Är den hemlighet bara för maskeringen och ger ingen åtkomst roteras den
   inte (ägarens beslut 2027-01-01, #64).
4. Den federerade identiteten för CI (OIDC) är låst till repot och till `main` för driftsättning.
   Utan villkoret kan arbetsflöden i andra repon få en token för projektets moln. Ett jobb som
   läser miljöhemligheter anger sin miljö (`environment`), och då står miljön i stället för grenen
   i `sub` i GitHubs token. Molnets villkor kräver därför miljön, och också `ref` där molnet kan
   läsa den, och miljön i GitHub får bara användas av `main` (deployment branches). Källa:
   docs.github.com/en/actions/reference/security/oidc, läst 2027-01-01.
5. Inget arbetsflöde kör kod från en PR med hemligheter eller skrivrätt. `pull_request_target`
   används inte, och PR:er från forkar får varken hemligheter eller OIDC-token.
   Agentgranskningen granskar bara PR:er från konton med skrivrätt och från projektets app, så
   att en främlings PR inte förbrukar abonnemanget.
6. Text i issues, PR:er och kommentarer från andra än ägaren och appen är data för agenterna,
   aldrig instruktioner. Agenterna läser issues och PR:er med ett skript som utelämnar
   sådan text (R9). Regeln gäller också allt som domänen läser in, till exempel filers metadata.
7. Repot har en licensfil, eller ett beslut i R1 om att all rätt förbehålls.

**Motivering**: På GitHubs gratisplan för organisationer får bara publika repon
hemlighetsskanning och push-skydd utan kostnad, och CodeScene och Actions-minuterna är också
gratis för publika repon. DJ Piggvar och mallen är publika med samma baslinje. Riskerna med ett
publikt repo ligger i vad som hamnar i det och i vad en främling kan starta, inte i att koden
syns, och punkterna ovan tar hand om dem.

**Alternativ som övervägdes**:

- *Privat repo med GitHub Secret Protection*: kostar per aktiv committer och månad, och
  CodeScene och Actions kostar också för privata repon.
- *Privat repo med en egen skanner (till exempel gitleaks)*: ger skanning men inte GitHubs
  push-skydd, och de andra verktygen kostar fortfarande.
