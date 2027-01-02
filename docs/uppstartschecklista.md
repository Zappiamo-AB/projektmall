# Uppstartschecklista

Bocka av och skriv datum. Manuella och externa steg sorteras efter ledtid och loggas i `docs/drift.md`.

Det som återstår efter avsnitt A blir inte en issue per rad. Skillen `boardkort` samlar det i
ett fåtal uppstartslappar per område, med raderna som sub-issues, och produktens första spec
skapas samtidigt med `/speckit-specify` så att boarden visar vad som ska byggas från början.

## A. Innan repot skapas

- [ ] GitHub-organisation och ägarkonto bestämda
- [ ] Git-identitet per katalog (`includeIf` i gitconfig) och rätt SSH-nyckel
- [ ] `gh` inloggad med rättigheten `workflow`
- [ ] `uv` och Python med minst versionen i `.python-version` först i PATH (Spec Kit, arbetssättets skript och prov, R1)
- [ ] Commit-adress: noreply-adress satt i alla gitconfig-filer innan första commit
- [ ] Organisationen: tvåfaktor krävs, förval av säkerhet för nya repon, appar bara på valda repon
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

- [ ] Säkerhetsbaslinje: hemlighetsskanning och push-skydd, Dependabot med regler för bot-PR:er,
      SHA-fästa actions, låsta CLI-verktyg i driftsättningen. Publikt repo: även SECURITY.md och
      privat rapportering, innan repot blir publikt
- [ ] Publikt repo (R7): inga riktiga personuppgifter, användardata, loggar eller miljöns id i
      repot, inget `pull_request_target`, OIDC låst till repot och `main`, licensfil eller beslut
      om att all rätt förbehålls. Ett privat repo har sitt skäl i R1
- [ ] Hemligheter: rotationsrutin provad och nästa rotation i kalendern
- [ ] Miljöns identifierare som ett arbetsflöde använder är miljöhemligheter
      (`gh secret set <namn> --env <miljö>`), ett värde per hemlighet, så att GitHub maskerar dem i
      publika loggar. En del av ett värde maskeras för sig med `::add-mask::`. En identifierare som
      är hemlighet bara för maskeringen roteras inte (R7 punkt 3)
- [ ] Innehållsriktlinje, om projektet har texter (tilltal, längd, inga påhittade fakta)
- [ ] Constitution anpassad från mallen och godkänd
- [ ] Repot skapat från mallen (`gh repo create --template`), mallens constitution återställd
      efter `specify init`, och `README.md` och `SECURITY.md` beskriver projektet, inte mallen
- [ ] Ruleset `main` på standardgrenen: PR krävs, kontrollerna "Arbetssättets verktyg" och
      "Projektets kontroller" krävs, ingen force-push och ingen borttagning, för alla. Bara
      deploy-nycklar får gå förbi, så att avbockningen kan pusha (klassiskt grenskydd kan inte
      göra det undantaget)
- [ ] Miljön `bocka-av`, som bara `main` får använda, med hemligheterna `BOCKA_AV_NYCKEL` (privat
      del av en deploy-nyckel med skrivrätt) och `PROJEKT_TOKEN` (token med skrivrätt till
      projektboarden), och repo-variabeln `PROJEKT_NUMMER` (boardens nummer). Boarden ägs av en organisation, inte ett personligt konto
- [ ] *Kontrollera main* (R5 punkt 6): arbetsflödet blir rött när en commit på `main` som inte är
      mergen av en PR ändrar något annat än `specs/*/tasks.md` och `docs/matt/historik.json`. När
      rulesetet är på plats sätts repo-variabeln `KONTROLLERA_MAIN_FRAN` till den senaste commiten
      på `main` (`gh variable set KONTROLLERA_MAIN_FRAN --body <sha, 40 tecken>`), så att
      uppstartens commits inte räknas. Nästa körning är grön. Blir den röd senare: granska
      commiten, återställ den med en PR om den är fel och byt deploy-nyckeln om den kan ha läckt.
      Flytta sedan fram variabeln. Gör det genast: efter 50 nya PR-merger blir kontrollen grön
      igen av sig själv. *Rebase and merge* ger rött, så använd squash
- [ ] Hemligheten `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token`) för agentgranskningen, och
      etiketterna `granska-igen` och `konflikt`
- [ ] Om autonoma sessioner ska användas (`docs/autonomt.md`, *Sätta upp sandlådan*):
      GitHub-appen installerad bara på repot, `agent/projekt.json` ifylld, repo-variabeln
      `AGENT_APP` med appens namn, kontrollen *Ägarens godkännande* krävd i rulesetet efter
      första mergen, 1Password-valvet med tjänstekontot, och skydden prövade med en session
      som försöker skriva en skyddad fil och nå en värd utanför listan
- [ ] `config/betrodda.toml` (R9): ägarens inloggningsnamn hos GitHub, appen som `<namn>[bot]`,
      markörerna, verktygsbotarna som kommenterar PR:er (till exempel CodeScenes och CodeQL:s) och
      boardens ägare och nummer. `python3 scripts/betrodd_text.py lista` visar titlarna, och
      `gh issue list` nekas i en ny session
- [ ] Är repot privat: `issues: read` under `permissions` i jobbet `granska` i
      `agentgranskning.yml`, så att granskaren kan läsa issuen (R9 punkt 7)
- [ ] Automatisk borttagning av grenar efter merge
- [ ] CodeScene kopplat, MCP installerad och sessionen omstartad. Kontrollera att CodeScene stöder projektets språk
- [ ] `Makefile` med `install`, `check`, `check-dok`, `test` och `e2e`, oavsett språk. Utan
      `check-dok` kör CI hela `make check` också för en ändring i bara dokument (R8 punkt 8).
      Projektets egna tester som läser dokument ingår i `check-dok`
- [ ] `python3` finns för arbetssättets hookar, och `tests/unit/test_*skydd*.py` är gröna
- [ ] `.claude/omraden.json` har testfilernas mönster för det valda språket
- [ ] Projektboard med fälten Status, Spec, Prioritet och Framdrift, och platshållarna i `.claude/agents/efterarbetare.md` ifyllda
  - Status: Specify, Clarify, Plan, Tasks, Implement, Review och Done, utan förvalt värde
    (boardens *Settings*, fältet *Status*). Byts alternativen via API:t (`updateProjectV2Field`)
    skrivs hela listan över: skicka med `id` för de alternativ som har kort, annars kan korten
    tappa sin status
  - Prioritet: ett eget enval på boarden med P1, P2 och P3. Använd inte *Priority* om det är
    märkt *Issue field*, eftersom det fältet hör till organisationen
  - Spec och Framdrift: textfält. `scripts/uppgifter.py` kräver att Framdrift är text
- [ ] Boardens arbetsflöden (menyn, *Workflows*): *Auto-add to project* på för repot, *Item added
      to project* av (nya kort hamnar i inkorgen utan status), *Pull request linked to issue* till
      Review, *Item closed* och *Pull request merged* till Done, och *Sync with issue status* av
- [ ] Uppstartslapparna per område med sub-issues och korten för produktens första spec på
      boarden (skillen `boardkort`)
- [ ] Budgetlarm skapat
- [ ] CI-driftsättning och OIDC (låst till repot) provade med en tom ändring
- [ ] Miljöerna som driftsätter får bara användas av `main` (deployment branches), och molnets
      villkor för OIDC kräver miljön, eftersom `sub` då har miljön i stället för grenen (R7 punkt 4)
- [ ] Jobb som kan få en molntoken (`id-token: write`) installerar npm-paket med
      `npm ci --ignore-scripts`, så att paketens installationsskript inte körs där. Ett
      paket som behöver sitt skript byggs i ett jobb utan molntoken
- [ ] Drift utan nyckelfiler: tjänsten kör med en identitet knuten till resursen, och nyckelskapande är avstängt där det går
- [ ] Testmiljö planerad (senast när riktiga personuppgifter eller mejl kommer in)
- [ ] Arkitekturkontroll i CI med ett test som visar att den fångar brott
- [ ] Granskningsjobb för PR-bilder med `paths-ignore`
- [ ] När projektet får end-to-end-tester eller skärmbilder (`docs/grindar.md`, *Tunga jobb i CI*,
      R8 punkt 11):
  - Skapas skärmbilder och video först när PR:en är klar för granskning, och kan en etikett starta
    dem tidigare?
  - Cachas webbläsare och systempaket per version, eller avbryts hämtningen och försöks igen?
  - Körs samma tester bara en gång per push, med resultatet delat som en artefakt?
- [ ] Första PR:n har fått en agentgranskning i CI, inte kommentaren *Agentgranskning hoppades
      över* (R9 punkt 7), och `konflikter.yml` har kört utan fel
- [ ] Första mergen med "Klara uppgifter" har bockats av i `tasks.md` och fått framdriften på
      boarden; squash som standard
- [ ] `.claude/settings.json`: hooken för betrodd text (R9) är kvar, och projektet har lagt till
      läsande kommandon och sina verktyg som tillåtna (inte python3/node)
- [ ] Låsta beroenden; `make check` går att köra i en ny worktree
- [ ] E2E-tester i mobil viewport
- [ ] CI-tider mätta och cache för tunga steg
- [ ] Framdriftsvy i det verktyg ägaren tittar i
- [ ] Ett beslut per fil (research/ med index), och alla löpnummer (task-id, beslut, krav,
      scenarier) från ett gemensamt reservationsverktyg med CI-kontroll mot dubbletter i öppna PR:er
- [ ] `config/grindar.json` ifylld för språket, adaptrar för språk utan adapter i mallen, och
      grindarna i `make check` (`docs/grindar.md`)
- [ ] Arkitekturgrind med baslinje (cykler, dubbletter, filer som ändras ihop)
- [ ] Täckning på alla testnivåer (LCOV per nivå) och scenariomärkning av tester, med
      täckningens och kravmatrisens baslinjer
- [ ] Tidsgräns på varje testkommando, med `scripts/tidsgrans.py` (R8 punkt 10)
- [ ] Alla worktrees under en gemensam katalog som sessionerna har behörighet till
- [ ] Ägarens skal och operativsystem i CLAUDE.md
- [ ] Röktest i testmiljön genom hela kedjan, och provmejl till varje mottagaradress. Jobbet för
      prod har röktestet i `needs`, utan `always()` eller `continue-on-error` som släpper förbi ett
      rött röktest
- [ ] Plan för demo med riktiga användare efter första storyn
