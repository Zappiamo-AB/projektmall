# Grindarna: arkitektur, täckning och kravmatris

Tre grindar jämför projektet med en baslinje som bara får bli bättre (beslut R8 i
`specs/001-arbetssatt/research/R8-grindar.md`). Grindarna fallerar när något blir sämre, säger
till när något blir bättre och ändrar aldrig baslinjen själva.

| Grind | Fallerar när | Baslinje |
|-------|--------------|----------|
| `scripts/arkitekturgrind.py` | en ny kontext, en ny kontext i fan-in eller fan-out, en ny cykel, ett nytt filpar med dubbletter, en kommentar `jscpd:ignore`, ett nytt par filer i olika kontexter som ändras ihop | `config/arkitektur-baslinje.json` |
| `scripts/tackningsgrind.py` | den totala täckningen (rader och grenar) är lägre | `config/tackning-baslinje.json` |
| `scripts/kravmatrisgrind.py` | ett acceptansscenario utan test som inte står bland de kända luckorna, eller ett test vars märkning eller namn inte stämmer med specen | `config/kravmatris-baslinje.json` |

Kärnan är Python med bara standardbiblioteket, som hookarna, och kräver Python med minst
versionen i `.python-version` (R1). Det som beror på domänkodens språk lämnas av en *adapter*, ett
kommando som skriver JSON på stdout, och av testverktygets LCOV-fil. Inställningen står i
`config/grindar.json`. Grindarna, inställningen, baslinjerna och `scripts/adaptrar/` hör till
kärnans skydd, liksom måtten i varje PR (`scripts/matt.py`, `scripts/matt_insamling.py` och
`docs/matt/historik.json`), `scripts/dokumentandring.py` och `scripts/tidsgrans.py`, så en autonom
session kan inte sänka ribban.

## Inställningen

`config/grindar.json` har ett avsnitt per grind. Ett skript kräver bara sitt eget avsnitt. I
ett kommando byts `{rot}` mot projektets rot, och kommandot körs i roten.

```json
{
  "arkitektur": {
    "kontexter": "src/exempel",
    "kompositionsrot": "ingangar",
    "beroenden": ["python3", "scripts/adaptrar/python_beroenden.py", "--kontexter", "src/exempel"],
    "dubbletter": {
      "kataloger": ["src"],
      "format": ["python"],
      "filandelser": [".py"],
      "jscpd": ["npx", "--prefix", "{rot}", "--no-install", "jscpd"]
    }
  },
  "tackning": {
    "data": ".tackning",
    "nivaer": ["unit", "integration", "e2e"],
    "grindens_nivaer": ["unit", "integration"],
    "kallor": ["src", "scripts"]
  },
  "kravmatris": {
    "tester": ["uv", "run", "python", "scripts/adaptrar/python_tester.py"]
  }
}
```

- `arkitektur.kontexter`: katalogen med en underkatalog per avgränsad kontext. Den används för
  att se vilka filer i gitloggen som hör till vilken kontext.
- `arkitektur.kompositionsrot`: kontexten som kopplar ihop de andra. Den får bero på alla och
  räknas inte som kontext. Får saknas.
- `arkitektur.dubbletter`: utan `kataloger` körs inte jscpd, och projektet har då ingen grind för
  dubbletter. jscpd låses i projektets `package.json` (`npm install --save-dev --save-exact
  jscpd`), så att grinden inte hämtar paket när den körs.
- `tackning.grindens_nivaer`: nivåerna som grinden jämför tillsammans. E2E brukar stå utanför,
  eftersom den inte körs i varje jobb.
- `tackning.kallor`: katalogerna som räknas. En tom lista räknar alla filer i LCOV-filerna.

## Formaten

**Beroendena** (`arkitektur.beroenden`) är kontexterna med de andra kontexterna som var och en
beror på. Varje kontext som nämns ska själv vara en nyckel, och kompositionsroten tas med:

```json
{"beroenden": {"bokning": ["gemensamt"], "mejl": ["bokning", "gemensamt"], "gemensamt": [], "ingangar": ["bokning", "mejl"]}}
```

**Testerna** (`kravmatris.tester`) är ett objekt per test. `niva` är testnivån, som katalogen
under `tests/`. `markningar` är paren av spec och scenario som testet hör till. `bevis` är
scenarierna som testet sparar ett bevis för (skärmbild), och `bevis_utan_strang` säger att ett
bevis tas med ett id som inte står som text i koden. `fel` är testfilerna som adaptern inte
kunde läsa, och då fallerar grinden.

```json
{"tester": [{"id": "tests/unit/test_boka.py::test_us1_s1_bokar", "niva": "unit", "namn": "test_us1_s1_bokar",
             "markningar": [["001", "us1_s1"]], "bevis": [], "bevis_utan_strang": false}],
 "fel": []}
```

Testets namn ska ha scenariots id (`test_us1_s1_…`, eller `test_001_us1_s1_…` med specen), och id:t
i namnet ska stämma med märkningen.

**Täckningen** är en LCOV-fil per testnivå i datakatalogen: `.tackning/<niva>.lcov`. Grinden
räknar raderna (`DA`) och grenarna (`BRDA`).

## Adaptrar per språk

| Språk | Beroenden | Tester med märkning | LCOV |
|-------|-----------|---------------------|------|
| Python | `scripts/adaptrar/python_beroenden.py` (följer med, bara standardbiblioteket) | `scripts/adaptrar/python_tester.py` (följer med, kräver pytest) med `@pytest.mark.scenario("001", "us1_s1")` | `pytest --cov --cov-branch` och sedan `coverage lcov -o .tackning/<niva>.lcov` |
| Go | skriv en adapter som läser `go list -json ./...` och för varje paket under kontexternas katalog tar `Imports` som ligger i en annan kontext | skriv en adapter som läser en kommentar `// scenario: 001 us1_s1` ovanför varje `func Test…` | `go test -coverprofile` och `gcov2lcov` |
| Rust | skriv en adapter som läser `use crate::<kontext>` i varje fil under `src/<kontext>/` | skriv en adapter som läser en kommentar `// scenario: 001 us1_s1` ovanför varje `#[test]` | `cargo llvm-cov --lcov --branch` |

En ny adapter läggs i `scripts/adaptrar/` med prov i `tests/unit/`, och kommandot skrivs i
`config/grindar.json`. Adaptern får vara skriven i projektets eget språk.

## Makefile och CI

Grindarna körs från projektets `Makefile`, så att `make check` och CI kör dem. Exempel för
Python med två testnivåer. Målet `pythonversion` står först i `install` och `check`, så att
en för gammal `python3` stoppar med ett fel som säger vilken version som krävs (R1). Med
`make -j` körs målen parallellt, och då kan ett annat fel komma först:

```make
# Den totala tidsgränsen i sekunder för varje testkommando (R8 punkt 10)
TIDSGRANS ?= 600
# Antalet parallella arbetare i pytest-xdist, som i CI (R1 punkt 8). 0 kör testerna i följd
ARBETARE ?= 4

pythonversion:  ## Arbetssättets skript och grindarna kräver golvet i .python-version eller nyare (R1)
	@test -f .python-version || { echo ".python-version saknas (R1)" >&2; exit 1; }
	@python3 -c 'import sys; golv = tuple(map(int, open(".python-version").read().split(".")[:2])); sys.version_info[:2] >= golv or sys.exit("Python %d.%d eller nyare krävs (.python-version, R1), python3 är " % golv + sys.version.split()[0])'

install: pythonversion  ## Projektets beroenden
	uv sync

lint:  ## ruff med reglerna i ruff.toml och shellcheck, med fasta versioner som i CI (R1 punkt 5 och 6)
	uv run --no-project --with ruff==0.17.8 ruff check .
	uv run --no-project --with ruff==0.17.8 ruff format --check .
	uv run --no-project --with shellcheck-py==0.12.0.1 shellcheck --norc agent/*.sh

test:  ## Testerna med täckning per nivå i .tackning/
	mkdir -p .tackning
	for niva in unit integration; do \
	  COVERAGE_FILE=.tackning/$$niva.coverage python3 scripts/tidsgrans.py $(TIDSGRANS) -- \
	    uv run --with pytest-xdist==3.9.0 python -m pytest tests/$$niva -n $(ARBETARE) --cov --cov-branch -q && \
	  COVERAGE_FILE=.tackning/$$niva.coverage uv run coverage lcov -o .tackning/$$niva.lcov || exit 1; \
	done

arkitekturgrind:  ## Arkitekturmåtten mot config/arkitektur-baslinje.json
	python3 scripts/arkitekturgrind.py

tackningsgrind: test  ## Den totala täckningen mot config/tackning-baslinje.json
	python3 scripts/tackningsgrind.py

kravmatrisgrind:  ## Luckorna och avvikelserna i kravmatrisen mot baslinjen
	python3 scripts/kravmatrisgrind.py

check: pythonversion lint arkitekturgrind kravmatrisgrind tackningsgrind

check-dok: lint kravmatrisgrind  ## Det som en ändring i bara dokument kan fälla (R8 punkt 9)
	python3 scripts/tidsgrans.py $(TIDSGRANS) -- uv run python -m pytest -q \
	  tests/unit/test_uppgifter.py::test_uppgifts_id_ar_unika_i_alla_specar \
	  tests/unit/test_researchnummer.py::test_researchnummer_ar_unika_i_alla_specar

# Rapporterna och baslinjerna. En ny baslinje motiveras i PR:en.
arkitekturmatt:
	@python3 scripts/arkitekturmatt.py
tackning:
	@python3 scripts/tackning.py
kravmatris:
	@python3 scripts/kravmatris.py
arkitekturbaslinje:
	python3 scripts/arkitekturmatt.py --skriv-baslinjen
tackningsbaslinje:
	python3 scripts/tackning.py --skriv-baslinjen
kravmatrisbaslinje:
	python3 scripts/kravmatris.py --skriv-baslinjen
```

Testerna körs parallellt med `pytest-xdist` (R1 punkt 8). Projektet behöver inte lägga till det i
`pyproject.toml`: `uv run --with pytest-xdist==3.9.0` lägger det ovanpå projektets miljö, och
`python -m pytest` gör att pytest hittar det där. pytest och pytest-cov kommer från projektets
utvecklingsberoenden. Versionen och antalet arbetare är desamma som i steget i jobbet
*Arbetssättets verktyg*, och ett prov håller `ci.yml` och exemplet lika. Det läser inte projektets
`Makefile`, så ändra alla tre samtidigt. `make test ARBETARE=2` ändrar antalet för en körning,
och `ARBETARE=0` kör testerna i följd, till exempel vid felsökning.

Varje testkommando har en total tidsgräns med `scripts/tidsgrans.py`, eftersom macOS saknar GNU
`timeout` (R8 punkt 10). Överskrids gränsen avbryts kommandot och dess barnprocesser, och
slutkoden är 124. I exemplet gäller gränsen varje testnivå för sig. Sätt `TIDSGRANS` så att den
rymmer en normal körning med marginal, men är kortare än jobbets `timeout-minutes` i `ci.yml`.
Skriv också ett nytt testkommando, till exempel för e2e, efter `tidsgrans.py`.

`make check-dok` är den korta kontrollen för en ändring i bara dokument (R8 punkt 9): `lint`,
`kravmatrisgrind` och proven att uppgifts-id:na och beslutsnumren är unika. Kör den lokalt när du
bara har ändrat dokument. CI kör den enligt *Dokumentändringar i CI* nedan. Har projektet egna
tester som läser en `.md`-fil i `specs/` eller `docs/`, till exempel i `tests/integration`, läggs
de till i målet. Annars hoppas de över vid en dokumentändring.

Målet `lint` kör ruff med `ruff.toml` i roten, som är den enda ruffkonfigurationen för både
arbetssättets skript och projektets kod. Lägg projektets ruffregler där, inte under
`[tool.ruff]` i `pyproject.toml`: ruff använder `ruff.toml` och läser då inte de andra
inställningarna. `target-version` i `ruff.toml` ska stämma med `.python-version`, som ruff inte
läser, och ruffversionen står på tre ställen som ett prov håller lika: `required-version` i
`ruff.toml`, målet `lint` och steget i jobbet *Arbetssättets verktyg* (R1 punkt 5).

Undantag i koden, till exempel `# noqa`, `# ruff: ignore`, `# fmt: skip` och `# isort: off`, är
förbjudna i alla `.py`- och `.pyi`-filer, även projektets egna. Ett prov i `tests/unit` fäller dem
och skriver ut fil och rad. Rätta fyndet i koden i stället. Tar ett befintligt projekt in den här
regeln rättas dess undantag i samma PR (R1 punkt 5).

Målet `lint` kör också shellcheck på skalskripten, med samma rad som steget i jobbet
*Arbetssättets verktyg*. uv hämtar shellcheck ur paketet `shellcheck-py`, så inget behöver
installeras. I ett projekt står raden på tre ställen: i `ci.yml`, i exemplet ovan och i projektets
`Makefile`. Lägg till projektets egna skalskript sist på raden på alla tre. Ett prov håller
versionen lika i `ci.yml` och exemplet och fallerar om ett skalskript i git (sh, bash, dash eller
ksh) saknas på någon av de två raderna. Det läser inte projektets `Makefile`. `--norc` gör att
ingen `.shellcheckrc` eller `.editorconfig` kan stänga av regler, och ett undantag i ett skript
kräver ägarens ja (R1 punkt 6).

Arkitekturgrindens historik behöver hela gitloggen och `origin/main`. Jobbet *Projektets
kontroller* i `.github/workflows/ci.yml` hämtar därför med `fetch-depth: 0`. Grenens commits
räknas som en commit, som de blir efter squash-mergen, och avbockningarna (`chore(tasks)`)
räknas inte.

Jobben *Projektets kontroller* och *Måtten i PR:en* installerar tolken med
`actions/setup-python` och `python-version-file: .python-version`, och steget *Pythonversionen
stämmer med .python-version* fäller jobbet om `python3` har en annan `3.NN`. *Måtten i PR:en*
läser filen från `main`, som skripten. *Projektets kontroller* installerar också uv med samma
setup-uv och version som *Arbetssättets verktyg*, för `uv sync` och `uv run` i exemplet ovan.
Där står versionssteget efter installationerna och före de första stegen som kör `python3` eller
`make`, så att det kontrollerar samma PATH som `make check` får (R1 punkt 4).

### Dokumentändringar i CI

Har bara dokument ändrats sedan PR:en senast var grön kör *Projektets kontroller* steget
`make check-dok` i stället för `make check` (R8 punkt 8). Jobbet körs ändå, så att den krävda
kontrollen får ett svar. *Arbetssättets verktyg* körs alltid helt, eftersom proven läser dokument.

`scripts/dokumentandring.py` avgör det i ett steg i jobbet. Det jämför PR:ens senaste commit med
den senaste tidigare commiten i PR:en där jobbet blev grönt och `make check` kördes och blev grönt.
Vilka filer som är dokument står bara i skriptet. Är något annat ändrat, eller går det inte att
avgöra, körs hela kontrollen, till exempel efter en ombasering, efter en merge av `main` och när
`Makefile` saknar målet `check-dok`. Vid push till `main` körs alltid allt. Jobbets sammanfattning
säger vilken grön commit resultatet bygger på, eller varför allt körs.

Skriptet ser inte att `main` har fått ny kod sedan den gröna körningen. Den risken är accepterad:
en krock utan textkonflikt syns i den hela kontrollen på `main` efter mergen (R8 punkt 8). Är du
osäker, ombasera grenen på `main`, så körs allt.

Skriptet känner igen jobbet och steget på namnen *Projektets kontroller* och `make check`. Byter de
namn i `ci.yml` ska de bytas i skriptet också, annars körs alltid hela kontrollen.

## Tunga jobb i CI

Mallen har inga end-to-end-tester, skärmbilder eller webbläsare. Ett projekt som får dem följer
tre regler, oavsett teknikstack (R8 punkt 11). De är inte prövade i ett projekt än, så kontrollera
exemplen mot GitHubs dokumentation när de tas in.

**1. Tungt granskningsunderlag skapas först när PR:en är klar för granskning.** Skärmbilder och
video är till för granskaren och behövs inte i utkast. En etikett startar jobbet tidigare.
Kontrollerna som krävs för merge ligger i `ci.yml` och körs i utkast som vanligt. Jobbet med
underlaget får inte vara en krävd kontroll. I ett eget arbetsflöde:

```yaml
on:
  pull_request:
    types: [opened, reopened, synchronize, ready_for_review, labeled]

jobs:
  skarmbilder:
    if: >-
      (github.event.action == 'labeled' && github.event.label.name == 'skärmbilder')
      || (github.event.action != 'labeled' && !github.event.pull_request.draft)
```

Etiketten startar jobbet en gång. Ta bort den och sätt den igen för nya bilder i utkastet.

**2. Det som hämtas i varje körning cachas per version, eller avbryts och försöks igen.** Annars
beror CI på en annan servers hastighet. Cachen har verktygets version i nyckeln, så att en ny
version hämtas en gång. Prova att cachen går fortare att hämta än originalet. Det som inte går
att cacha får en kort gräns och ett nytt försök:

```yaml
- name: Systempaketen
  run: |
    for forsok in 1 2 3; do
      python3 scripts/tidsgrans.py 120 -- <kommandot som hämtar> && exit 0
    done
    exit 1
```

Kommandot ska tåla att avbrytas och köras igen. `tidsgrans.py` kan inte avbryta processer som
körs som en annan användare, till exempel med `sudo`. Kör då hela skriptet med `sudo`.

**3. Samma tester körs en gång per push.** Behöver två jobb resultatet kör ett jobb testerna och
sparar det som en artefakt, som det andra läser. Jobb som inte beror på varandra har inget
`needs` mellan sig och körs parallellt. Jobbet som kör PR:ens kod får bara läsa, och jobbet som
skriver i PR:en kör ingen kod från den:

```yaml
jobs:
  e2e:
    permissions:
      contents: read
    steps:
      # … kör testerna och spara resultatet med actions/upload-artifact
  underlag:
    needs: e2e
    permissions:
      contents: read
      pull-requests: write
    steps:
      # … checka ut main, hämta resultatet med actions/download-artifact och kommentera PR:en
```

Artefakten kommer från PR:ens kod, så `underlag` behandlar den som data och kör inget ur den.

## Måtten i varje PR

Varje PR får en kommentar med måtten, värdet på `main` och skillnaden, och trendgrafer i
Mermaid över de senaste 20 mergarna. Måtten är täckningen för grindens nivåer och för alla
nivåer, scenarierna med test, luckorna, avvikelserna, cyklerna, beroendena, paren som ändras
ihop och de dubblerade blocken. Varje linje i graferna har ett kort namn i grafens förklaring (R8
punkt 6). En grind utan avsnitt i `config/grindar.json` ger mått som
saknas.

- Jobbet *Projektets kontroller* kör `scripts/matt_insamling.py` efter `make check`, också när
  den fallerar, och sparar måtten som artefakten `matt`. Rapporterna för täckningen och
  kravmatrisen står i jobbets sammanfattning. Jobbet har bara läsrätt (`contents` och
  `actions`), eftersom det kör PR:ens kod.
- Körs `make check-dok` i stället för `make check` hämtar jobbet artefakten `matt` från den gröna
  körningen till `matt-gron/`. Täckningens och arkitekturens mått tas därifrån. Kravmatrisens mått
  räknas om med `scripts/matt_insamling.py --fran matt-gron/matt.json`, eftersom de läser
  `spec.md`. Resultatet sparas som en ny artefakt `matt`, så att kommentaren och *Bocka av* hittar
  det. Saknas artefakten skrivs en notis, och inga mått sparas. Misslyckas omräkningen blir jobbet
  rött, och inga mått sparas (R8 punkt 8).
- Jobbet *Måtten i PR:en* checkar ut `main` (PR:ens bas), läser artefakten och skriver eller
  uppdaterar kommentaren med `scripts/matt.py`. Det har rätt att skriva på PR:er men kör ingen
  kod från PR:en, och `matt.py` tar bara emot tal för de kända måtten. Bara en kommentar från
  `github-actions[bot]` som börjar med markören uppdateras. Det körs inte för PR:er
  från forkar eller från Dependabot.
- *Bocka av* lägger efter varje merge till en rad i `docs/matt/historik.json` med måtten från
  PR:ens sista körning, i samma commit som avbockningen.

Kommentaren och historiken kommer igång av sig själva när projektet har en `Makefile` med
`check` och en ifylld `config/grindar.json`. Historiken börjar med den första mergen efter det.

## Första baslinjen

1. Fyll i `config/grindar.json` för projektets språk och kontexter.
2. Kör `make arkitekturbaslinje`, `make test` och `make tackningsbaslinje`, och
   `make kravmatrisbaslinje`.
3. Committa baslinjerna i samma PR som `Makefile`, med en rad om varför de ser ut som de gör.
   Trösklarna i arkitekturbaslinjen (`dubbletter.min_tokens`, `historik.fonster`,
   `historik.min_commits_par` och `historik.min_commits_testfil`) behålls när baslinjen skrivs om.

## Kända begränsningar

- Spårningen av anrop mellan kontexterna i ett scenarios tester (`make spar` i DJ Piggvar) och
  täckningen per scenario finns inte i mallen. Båda kräver språkets egen instrumentering.
- Python-adaptern för beroenden räknar bara importer i filerna under kontexternas kataloger,
  inte dynamiska importer (`importlib`).
