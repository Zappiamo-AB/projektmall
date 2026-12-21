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
| `SECURITY.md` | Hur säkerhetshål i mallen rapporteras. Repot är publikt |
| `specs/001-arbetssatt/` | Startspec för arbetssättet: besluten om teknikstack, mallen, roller, granskning och parallella sessioner |
| `.claude/agents/` | Subagenterna `utforskare`, `testskrivare`, `implementerare`, `forgranskare` och `efterarbetare` |
| `.claude/skills/` | `granska-pr`, `kodhalsa`, `acceptanstester` och `lager-och-kontexter` |
| `scripts/omradesskydd.py`, `scripts/subagentskydd.py` | Hookarna som håller subagenterna till sina områden (Python, bara standardbiblioteket) |
| `.claude/omraden.json` | Testfilernas mönster. Ta med `tests/**` i alla språk, så att hookarnas prov i `tests/unit/` hör till testskrivaren, till exempel `["tests/**"]` (Python), `["**/*_test.go", "tests/**"]` (Go) eller `["tests/**", "src/**/tests.rs"]` (Rust) |
| `tests/unit/test_*skydd*.py` | Proven för hookarna: `uv run --no-project --with pytest==8.4.2 python -m pytest tests/unit`, eller projektets `make check` |

## Starta ett nytt projekt

1. Gå igenom `docs/uppstartschecklista.md`, avsnitt A (innan repot skapas).
2. Skapa repot och kör `specify init --ai claude`.
3. Kopiera `.gitignore`, `CLAUDE.md`, `.claude/`, `.github/`, `docs/`, `scripts/`, `specs/`, `tests/` och
   `.specify/memory/constitution.md` från mallen.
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
- Arbetsflödena för avbockning, agentgranskning i CI och konflikter och reservationsverktyget för
  löpnummer kommer i en senare version.

## Ursprung

Version 1.4.0, 2026-12-21. Roller, granskningsflöde och startspec från DJ Piggvar (issue dj-piggvar#137), oberoende av domänkodens språk. Tidigare: 1.3.0 (2026-12-21, säkerhetsanalysen), 1.2.0 (2026-12-20), 1.1.0 (2026-12-14, constitution 2.6.0) och 1.0.0 (2026-12-12, constitution 2.3.1).
