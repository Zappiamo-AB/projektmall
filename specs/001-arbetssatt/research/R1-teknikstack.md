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

**Python 3.12 eller nyare** för arbetssättets skript och hookar (ägarens beslut 2026-12-26,
issue #12). Kravet att de ska fungera med macOS `/usr/bin/python3` (3.9) släpps, utan undantag:
3.9 får inga säkerhetsrättelser sedan oktober 2025, löftet kontrollerades inte i CI och var redan
brutet i ett projekt.

1. `python3` först i PATH ska vara 3.12 eller nyare. Målet `pythonversion` i projektets
   `Makefile` kontrollerar det först i `make install` och `make check` och stannar med ett fel
   som säger vad som saknas (exemplet i `docs/grindar.md`). CI kör arbetssättets prov med
   Python 3.12, så att golvet provas. Kravet gäller också i den autonoma sessionen, som ärver
   PATH från starten: rollernas hookar (`scripts/omradesskydd.py`, `scripts/subagentskydd.py`)
   och kommandot `fraga` körs med `python3` först i PATH, inte med den fasta tolken.
2. Den autonoma sessionen anropar tolken med den fasta sökvägen
   `/opt/homebrew/bin/python3.12 -E -s` i stället för `/usr/bin/python3`: starten
   (`agent/start.sh`, `agent/i_sandladan.sh`), hookarna som `scripts/agentskydd.py` skriver till
   sessionen och proxyns `scripts/agenttoken.py` i profilen från `scripts/agentprofil.py`.
   Starten avbryter om tolken saknas. Sökvägen är Homebrews på en Mac med Apple-chip, så den
   autonoma sessionen kräver en sådan. Den fasta sökvägen och `-E -s` gör att PATH och
   miljövariabler inte kan byta tolk.
3. `/opt/homebrew` ägs av användaren, inte av systemet, och `-E -s` stänger inte `.pth`-filer
   i tolkens egen `site-packages`. Skyddet bygger därför på att sessionen inte får skriva under
   `/opt/homebrew`. Profilen har en egen Seatbelt-regel som nekar skrivning där, så att skyddet
   gäller oavsett nonos bas och grupperna i `agent/projekt.json`. Proven kontrollerar profilen,
   nonos upplösta profil och ett riktigt skrivförsök i sandlådan.

4. **En källa för versionen** (ägarens beslut 2026-12-27, issue #21). Golvet och den fasta
   tolkens version står bara i `.python-version` i repots rot, i formatet `3.NN` eller `3.NN.N`
   (ägarens beslut 2026-12-27, efter förgranskningen av PR #22). Det är
   standardfilen som uv läser, också med `--no-project`. I ett Python-projekt från mallen gäller
   samma fil projektets egen kod, så arbetssättet och projektet kör samma Python.
   - Den fasta tolken är `/opt/homebrew/bin/python` följt av `3.NN` ur filen, i
     `scripts/agentskydd.py`, `scripts/agentprofil.py`, `agent/start.sh` och
     `agent/i_sandladan.sh`. Shellskripten läser filen själva, innan någon Python behövs.
   - Formatet kontrolleras strikt, med bara ASCII-siffror. Rättelsedelen i `3.NN.N` har en
     eller flera siffror (`3.12.8`, `3.12.16`, till exempel efter `uv python pin`), och då
     används bara `3.NN` i sökvägen. Saknas filen eller har den ett
     annat format startar ingen session och hooken nekar, så att filen inte kan peka tolken någon annanstans.
   - Filen hör till kärnans skyddade filer (`KARNANS_FILER` i `scripts/agentskyddat.py`).
   - Målet `pythonversion` jämför `python3` med filen, och CI-jobbet *Arbetssättets verktyg*
     låter uv läsa filen i stället för att ange versionen. Ett prov som bara körs i GitHub
     Actions visar att tolken där har versionen i filen.
   - CI-jobben *Projektets kontroller* och *Måtten i PR:en* kör `python3` direkt, i `make check`
     och i stegen för måtten, så `uv run` räcker inte där. De installerar tolken med
     `actions/setup-python` och `python-version-file: .python-version` direkt efter
     utcheckningen, så att den står först i PATH för alla steg som följer (ägarens beslut
     2026-12-27, issue #20). setup-uv:s `python-version` åsidosätter `.python-version` och
     används inte. *Måtten i PR:en* läser filen från `main`, som den checkar ut, och kör
     alltså både tolken och skripten från `main`. Ett steg i båda jobben fäller jobbet om
     `python3` inte har `3.NN` ur filen, och ett prov kontrollerar stegen i `ci.yml`.
   - *Projektets kontroller* installerar också uv med samma version och samma fästa
     setup-uv som *Arbetssättets verktyg*, eftersom Makefile-exemplet kör `uv sync` och
     `uv run` (ägarens beslut 2026-12-27, issue #20: "Inkludera uv-installation här.").
   - Kommentarer och dokument hänvisar till golvet i `.python-version` i stället för att
     upprepa siffran. Ett prov fallerar om versionen står hårdkodad i arbetssättets filer
     (`scripts/`, `agent/`, `.claude/`, `.github/`, `docs/`, `tests/unit/`, `README.md` och
     `CLAUDE.md`), utom i versionsraden i `README.md`. Den här filen är undantagen. En
     version räknas när den står efter `python`, `python `, `Python `, `python@` eller
     `python3` (med eller utan backticks och mellanslag), eller som `py312`, `cp312` eller
     `(3, 12)`. Ett ensamt decimaltal, som `pris == 3.12` i projektets tester,
     räknas inte (förgranskningen av PR #22).
   - Projektets egna verktygsfiler kan inte hänvisa till en annan fil och upprepar därför
     versionen, till exempel `requires-python` i `pyproject.toml`, `uv.lock` och
     `target-version` i `ruff.toml`. De ändras vid ett byte.

   Ett byte till en nyare Python är då: ändra `.python-version` och projektets verktygsfiler,
   installera `python@<versionen>` med Homebrew och kör proven. 3.12 får säkerhetsrättelser
   till 2028-10 (peps.python.org/api/release-cycle.json, hämtad 2026-12-27), och rättelserna
   inom 3.12.x kommer med `brew upgrade` utan ändring i repot.

5. **Lint och formatering med ruff** (ägarens beslut 2026-12-27, issue #17).
   - `ruff.toml` i repots rot är den enda ruffkonfigurationen, för arbetssättets skript och
     för projektets egen Pythonkod. Har både `ruff.toml` och `pyproject.toml` ruffinställningar
     vinner `ruff.toml`, och ruff slår inte ihop dem (docs.astral.sh/ruff/configuration,
     "Config file discovery"). Ett projekt lägger därför sina ruffregler i `ruff.toml`, inte
     under `[tool.ruff]` i `pyproject.toml`.
   - Reglerna är `E`, `F`, `W`, `I`, `UP` och `B` med `line-length = 100`, uttryckligen valda
     så att en ny ruffversion inte byter regler i tysthet. Fynden rättas i koden, utan undantag
     i konfigurationen.
   - Undantag i koden är också förbjudna (ägarens beslut 2026-12-29, issue #25): `noqa`,
     `ruff: noqa`, `flake8: noqa`, `ruff: ignore`, `ruff: file-ignore`, `ruff: disable`,
     `fmt: off`, `fmt: skip`, `yapf: disable` och `isort:`, med eller utan regelkod. Ett prov
     läser kommentarerna i alla `.py`- och `.pyi`-filer, även projektets egna. Ruff har ingen
     regel som förbjuder dem: `PGH004` fäller bara `noqa` utan regelkod, och `--ignore-noqa`
     rör varken `fmt:` eller `isort:` (docs.astral.sh/ruff/linter och /formatter; provat
     2026-12-29 med ruff 0.17.8). Undantag i Markdown och notebooks fångas i granskningen.
     Behöver ett projekt ett undantag ändras beslutet först, med ägarens ja.
   - `ruff format --check` ingår.
   - ruff läser inte `.python-version`, bara `requires-python` i `pyproject.toml`, och har
     annars förvalet `py311` (docs.astral.sh/ruff/settings, `target-version`; provat
     2026-12-27 med ruff 0.17.8). `target-version` i `ruff.toml` upprepar därför versionen
     (punkt 4), och ett prov fallerar om värdet inte stämmer med `.python-version`.
   - Versionen är fast, 0.17.8: i CI-steget i jobbet *Arbetssättets verktyg*, i målet `lint`
     i Makefile-exemplet (`uv run --no-project --with ruff==…`, utan dev-beroende i projektet)
     och med `required-version = "==0.17.8"` i `ruff.toml`. 0.17.8 hade funnits längre än
     Dependabots sju dagar när den valdes.
   - Inget steg i jobbet *Arbetssättets verktyg*, och inte heller jobbet självt, får ha
     `continue-on-error` eller `if`, oavsett värde, så att ett fynd inte kan döljas (ägarens
     beslut 2026-12-28, issue #34). Ett prov fäller nycklarna. Provet körs i samma jobb. Om
     pytest-steget eller jobbet hoppas över, eller om pytest-steget har `continue-on-error`,
     stoppar det därför inte ändringen i CI. Då fångas den bara när proven körs på annat håll
     eller i granskningen.
   - Fler sätt att dölja ett fel i jobbet fälls också av prov (ägarens beslut 2026-12-28, issue
     #35), oavsett värde:
     - `shell` på ett steg, och `defaults.run.shell` på jobbet eller flödet. Förvalet är
       `bash -e {0}`. Utan `-e` avgör bara det sista kommandot i steget resultatet
       (docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax,
       `jobs.<job_id>.steps[*].shell`). Andra nycklar under `defaults.run`, som
       `working-directory`, är tillåtna.
     - `needs` på jobbet. Fallerar jobbet det beror på hoppas det här jobbet över, och då
       blockerar det kanske inte en merge
       (docs.github.com/en/pull-requests/collaborating-with-pull-requests/collaborating-on-repositories-with-code-quality-features/troubleshooting-required-status-checks,
       "Handling skipped but required checks").
     - Ruffsteget kör exakt två rader, `ruff check .` och `ruff format --check .` med
       `uv run --no-project --with ruff==…` före. Då faller också `|| true`, `; true`, ett rör,
       `--exit-zero`, `set +e` och en smalare sökväg.
   - Utan prov: `|| true` på pytest-steget, eftersom provet körs i samma steg, andra
     rader i shellchecksteget (punkt 6), till exempel `set +e` eller `exit 0`, och
     `working-directory`, som kan ge ruff en smalare sökväg. De fångas i granskningen.
     Begränsningen ovan gäller också `shell` på pytest-steget.

6. **Lint av skalskript med shellcheck** (ägarens beslut 2026-12-28, issue #30).
   - shellcheck körs med uv ur PyPI-paketet `shellcheck-py`, som ruff:
     `uv run --no-project --with shellcheck-py==… shellcheck --norc agent/*.sh`. Samma rad står
     i ett steg i jobbet *Arbetssättets verktyg* och i målet `lint` i Makefile-exemplet, och
     ingen separat installation behövs.
   - Versionen är fast, 0.12.0.1, som innehåller shellcheck 0.12.0. Ett prov håller den lika på
     båda ställena. shellchecks README rekommenderar en bestämd version i CI, så att en ny
     version med nya varningar inte fäller bygget. 0.12.0 är den första versionen med SC2337
     (issue #28). Både den och paketet hade funnits längre än Dependabots sju dagar när de
     valdes. Dependabot bevakar inte versionen.
   - Paketet ges inte ut av shellchecks utvecklare. Binärerna i paketen för macOS arm64 och
     Linux x86_64 var identiska med dem i den officiella releasen v0.12.0 (SHA-256,
     kontrollerat 2026-12-28). Jämförelsen görs om vid ett versionsbyte.
   - Alla standardregler gäller, också nivåerna `info` och `style`. `--norc` gör att ingen
     `.shellcheckrc` eller `.editorconfig` kan stänga av regler. Fynden rättas i koden. Ett
     undantag kräver ägarens ja och skrivs i skriptet med `# shellcheck disable=` och skälet.
   - Alla skalskript i git för sh, bash, dash och ksh omfattas, med filändelse eller skalets
     shebang, utom `.specify/`, där Spec Kit lägger sina egna. Ett prov fallerar om ett skript
     inte omfattas av båda kommandona. Ett projekt lägger till sina egna skript på båda
     ställena och i sin `Makefile`, som provet inte läser.
   - Förbuden i punkt 5 mot `continue-on-error`, `if`, `shell`, `defaults.run.shell` och `needs`
     gäller också det här steget (issue #34 och #35).
   - Valdes bort: `brew install shellcheck`, som följer den senaste versionen, den
     förinstallerade i `ubuntu-latest`, som är 0.9.0 och saknar SC2337, och den officiella
     binären med kontrollsumma, som kräver egen kod för nedladdningen per plattform.

7. **Actions kör på Node.js 24 och får nya huvudversioner från Dependabot** (ägarens beslut
   2027-01-01, issue #54).
   - Varje action i `.github/workflows/` är fäst med commitens SHA, har taggen i en kommentar och
     har minst den huvudversion som vi har kontrollerat kör på Node.js 24. GitHub planerade att
     ta bort Node.js 20 ur runnern den 23 september 2026, och äldre actions körs på Node.js 24
     med en varning (github.blog/changelog/2025-09-19-deprecation-of-node-20-on-github-actions-runners).
   - Ett prov håller kravet och fäller en action som inte står i dess lista. En ny action förs in
     när `runs.using` i dess `action.yml` är kontrollerad, för en composite action också i de
     actions som den använder. Provet läser taggen i kommentaren och kontrollerar inte mot GitHub
     att SHA:n hör till den. Det görs i granskningen.
   - Dependabot föreslår också nya huvudversioner av actions, sju dagar efter att de kom.
     Tidigare spärrades de med `ignore`, och därför kom inget förslag när Node.js 20 avvecklades.
     Ändringsloggen läses före merge. Dependabots PR:er får ingen agentgranskning i CI och
     granskas med `/granska-pr` (R9 punkt 7). Ändrar en sådan PR `agentgranskning.yml` gäller
     regeln om manuell granskning i `CLAUDE.md`.
   - Valdes bort: att behålla spärren och leta efter nya huvudversioner för hand, eftersom
     inget påminner om det.

8. **Proven körs parallellt med `pytest-xdist`** (ägarens beslut 2027-01-02, issue #63).
   - Versionen är fast, 3.9.0, med fyra arbetare (`-n 4`), både i steget i jobbet *Arbetssättets
     verktyg* och i Makefile-exemplet. Antalet är begränsat så att parallella sessioner får plats
     på samma dator. I Makefile-exemplet ändras det med `ARBETARE`. Ett prov håller versionen
     och antalet lika på båda ställena.
   - Uppmätt 2027-01-02 på ägarens dator, 5 339 prov: 137 s i följd och 55 s med fyra arbetare.
     I CI tog proven 66 s i följd.
   - Valdes bort: `-n auto`, som tar alla kärnor från parallella sessioner.

Underlag, kontrollerat 2026-12-26: nono 0.84.0 med basen `python-dev` nekade skrivförsök på
`/opt/homebrew/.nono-prov`, `/opt/homebrew/lib/python3.12/site-packages/nono-prov.pth` och
`/opt/homebrew/Cellar/python@3.12/nono-prov` (`Operation not permitted`), medan arbetskatalogen
gick att skriva i. Gruppen `homebrew_macos` ger bara läsrätt (`nono profile groups
homebrew_macos`). `ubuntu-latest` (24.04) har Python 3.12.3 enligt actions/runner-images.
Samma ändring gjordes i ett projekt från mallen innan den togs hit.

**Alternativ som övervägdes**: [PROJEKT: de språk och moln som valdes bort, och varför.]

*Erfarenhet från DJ Piggvar*: Python och AWS valdes. TypeScript hade troligen gett något mer
framdrift, eftersom prislogiken var gemensam för webbläsare och server. AWS var ett rimligt val.
