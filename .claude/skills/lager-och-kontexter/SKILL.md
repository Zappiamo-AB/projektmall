---
name: "lager-och-kontexter"
description: "Var kod hör hemma i projektet: avgränsade kontexter, lagren doman, tillampning och adaptrar, publicerade moduler och arkitekturkontrollen. Förladdas hos implementeraren och utforskaren."
user-invocable: false
---

# Lager och kontexter

Kraven står i konstitutionen, princip IV (`.specify/memory/constitution.md`), och i
`CLAUDE.md`. Kontexterna, deras ansvar och relationer står i `docs/doman/kontextkarta.md`, och
begreppen i `docs/doman/ordlista.md`. Läs dem där. Den här skillen säger hur du hittar rätt
plats för koden.

## Var hör koden hemma?

Koden ligger i en katalog per kontext med en underkatalog per lager ([PROJEKT: t.ex.
`internal/<kontext>/<lager>/` i Go, en crate eller modul per kontext i Rust,
`src/<paket>/<kontext>/<lager>/` i Python]). Fråga i den här ordningen:

1. **Vilken kontext äger begreppet?** Slå upp det i ordlistan och kontextkartan. Finns
   begreppet inte i ordlistan är det ett nytt begrepp, och det ska in där i samma PR. Säg
   det till huvudagenten, som skriver ordlistan.
2. **Vilket lager?**

   | Lager | Här ligger | Får importera |
   |-------|-----------|---------------|
   | `doman` | Värdeobjekt, entiteter, aggregat och regler. Ingen I/O | Standardbiblioteket, kontextens egen `doman` och `gemensamt.doman` |
   | `tillampning` | Användningsfall och portar (protokoll som adaptrarna uppfyller) | `doman`, och andra kontexter via deras publicerade modul |
   | `adaptrar` | Externa tjänster, databaser, filer och HTTP ([PROJEKT: vilka]). Uppfyller portarna | `tillampning` och `doman` |

3. **Kopplar koden ihop ett användningsfall med adaptrar?** Då hör den hemma i `ingangar/`
   (hanterare, kommandon, jobb, den lokala servern). Där ligger ingen affärslogik.
4. **Delas det av alla kontexter?** `gemensamt/` är litet med avsikt. Lägg något där bara om
   det redan används av minst två kontexter och inte är ett domänbegrepp som en av dem äger.

## Mellan kontexter

- En kontext når en annan bara genom dess publicerade gränssnitt ([PROJEKT: t.ex. kontextens
  rotpaket i Go, det som `lib.rs` eller `mod.rs` gör `pub` i Rust, `<kontext>/__init__.py` i
  Python]). Behöver du något som inte är publicerat där läggs det till i gränssnittet.
  Importera inte ur ett inre lager.
- Reglerna som kontrolleras står under *Regler som arkitekturkontrollen tillämpar* i
  kontextkartan. Kontrakten finns i [PROJEKT: verktygets konfiguration, t.ex.
  `.go-arch-lint.yml` eller depguard i golangci-lint för Go, beroendena mellan crates i
  `Cargo.toml` för Rust, `[tool.importlinter]` i `pyproject.toml` för Python].
- `make arkitektur` kör kontrollen, och `make check` kör den tillsammans med resten. Ett
  brutet kontrakt rättas genom att flytta koden eller vända beroendet med en port, inte
  genom att ändra kontraktet.

## Namn

Kodnamn är på svenska enligt ordlistan, utan å, ä och ö. Använd ordlistans ord, inte en
synonym och inte det engelska ordet.

## Utanför `src/`

[PROJEKT: var systemtexter, regler som data, mallar och skript ligger.] Skripten som är hooks
använder bara standardbiblioteket.
