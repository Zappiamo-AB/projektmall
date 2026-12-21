# Projektmall

Startpunkt för nya mjukvaruprojekt med specdriven agentisk utveckling (GitHub Spec Kit och Claude Code).
Mallen bygger på lärdomarna i Company Brain: [MASTER_LärdomarMjukvaruutveckling](https://docs.google.com/document/d/1SmPP_2eU5Xl-erwiWc1o_FhbxcZTeLIaLUnTp4sBvww/edit) (`Zappiamos Kunskapsbank/05_Rutiner_Playbooks`).
Nya lärdomar skrivs in där först och förs sedan in här.

## Innehåll

| Fil | Vad |
|-----|-----|
| `.specify/memory/constitution.md` | Mall-constitution. Kopieras in efter `specify init` och anpassas i `/speckit-constitution` |
| `CLAUDE.md` | Regler för agenten som gäller i alla projekt |
| `.github/pull_request_template.md` | PR-mall med task-id, bevis per scenario och skärmbilder |
| `docs/uppstartschecklista.md` | Det som ska vara klart innan första spec och första merge |
| `docs/drift.md` | Mall för engångssteg och driftlogg |
| `docs/autonomt.md` | Autonoma sessioner: uppsättning, start, skydden, felsökning och kända begränsningar |
| `SECURITY.md` | Hur säkerhetshål i mallen rapporteras. Repot är publikt |
| `specs/001-arbetssatt/` | Startspec för arbetssättet: besluten om teknikstack, mallen, roller, granskning, parallella sessioner och autonoma sessioner |
| `.claude/agents/` | Subagenterna `utforskare`, `testskrivare`, `implementerare`, `forgranskare` och `efterarbetare` |
| `.claude/skills/` | `granska-pr`, `kodhalsa`, `acceptanstester`, `lager-och-kontexter` och `autonom-session` |
| `scripts/omradesskydd.py`, `scripts/subagentskydd.py` | Hookarna som håller subagenterna till sina områden (Python, bara standardbiblioteket) |
| `.claude/omraden.json` | Testfilernas mönster. Ta med `tests/**` i alla språk, så att hookarnas prov i `tests/unit/` hör till testskrivaren, till exempel `["tests/**"]` (Python), `["**/*_test.go", "tests/**"]` (Go) eller `["tests/**", "src/**/tests.rs"]` (Rust) |
| `scripts/uppgifter.py` | Nästa lediga uppgifts-id (`python3 scripts/uppgifter.py nasta`), avbockning efter merge och framdriften i fasernas issues och på boarden |
| `scripts/konflikter.py` | Etiketten `konflikt` på PR:er med textkonflikt eller id-krock mot `main` |
| `agent/`, `scripts/agent*.py` | Sandlådan för autonoma sessioner (nono, macOS): starten, hookarna och projektets inställning `agent/projekt.json`. Se `docs/autonomt.md` |
| `scripts/agarens_godkannande.py` | Kontrollen *Ägarens godkännande* på PR:er som agentens app har skapat eller pushat till |
| `.github/workflows/` | `ci.yml` (arbetssättets prov och projektets `make check`), `bocka-av.yml`, `konflikter.yml`, `agentgranskning.yml` och `agarens-godkannande.yml` |
| `.github/dependabot.yml` | Veckovisa förslag för actions. Projektet lägger till sitt språks ekosystem |
| `tests/unit/` | Proven för hookarna och skripten: `uv run --no-project --with pytest==8.4.2 --with pyyaml==6.0.4 python -m pytest tests/unit`, eller projektets `make check` |

## Starta ett nytt projekt

1. Gå igenom `docs/uppstartschecklista.md`, avsnitt A (innan repot skapas).
2. Skapa repot och kör `specify init --ai claude`.
3. Kopiera `.gitignore`, `CLAUDE.md`, `.claude/`, `.github/`, `agent/`, `docs/`, `scripts/`, `specs/`,
   `tests/` och `.specify/memory/constitution.md` från mallen. Fyll i `namn` och `repo` i
   `agent/projekt.json`, och resten när sandlådan ska användas (`docs/autonomt.md`).
4. Välj teknikstacken med ägaren och skriv beslutet i `specs/001-arbetssatt/research/R1-teknikstack.md`.
   Mallen är oberoende av domänkodens språk. Arbetssättets verktyg kräver `python3`.
5. Kör `/speckit-constitution` och fyll i alla `[PROJEKT: …]`-platshållare.
6. Fortsätt med checklistans avsnitt B och C.

## Mallen och projekten

Det finns inget masterprojekt och ingen automatisk synk (`specs/001-arbetssatt/research/R2-mallen-och-projekten.md`).
Varje projekt äger sina kopior och tar själv initiativ till att pröva nyheter i mallen.

## Kända begränsningar

- Rust: enhetstester som står i samma fil som koden kan inte delas mellan testskrivaren och
  implementeraren. Lägg testerna i egna filer (`tests/` eller `src/**/tests.rs` med
  `#[cfg(test)] mod tests;`).
- `scripts/uppgifter.py nasta` reserverar bara uppgifts-id. Beslut, krav och scenarier numreras
  för hand, och sessionen kontrollerar öppna grenar och PR:er innan den tar ett nummer.
- Sandlådan för autonoma sessioner fungerar bara på macOS, och skydden är prövade med nono
  0.84.0. Övriga kända hål står i `docs/autonomt.md`, *Kända begränsningar*.

## Ursprung

Version 1.6.0, 2026-12-21. Sandlådan för autonoma sessioner från DJ Piggvar, med projektets inställningar i `agent/projekt.json`, och kontrollen *Ägarens godkännande*. Tidigare: 1.5.0 (2026-12-21, kontrollerna i CI), 1.4.0 (2026-12-21, roller, granskningsflöde och startspec), 1.3.0 (2026-12-21, säkerhetsanalysen), 1.2.0 (2026-12-20), 1.1.0 (2026-12-14, constitution 2.6.0) och 1.0.0 (2026-12-12, constitution 2.3.1).
