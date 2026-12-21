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

## Starta ett nytt projekt

1. Gå igenom `docs/uppstartschecklista.md`, avsnitt A (innan repot skapas).
2. Skapa repot och kör `specify init --ai claude`.
3. Kopiera `CLAUDE.md`, `.github/`, `docs/` och `.specify/memory/constitution.md` från mallen.
4. Kör `/speckit-constitution` och fyll i alla `[PROJEKT: …]`-platshållare.
5. Fortsätt med checklistans avsnitt B och C.

## Ursprung

Version 1.3.0, 2026-12-21. Bygger på DJ Piggvar (constitution 2.7.0, säkerhetsanalysen 21 december). Tidigare: 1.2.0 (2026-12-20), 1.1.0 (2026-12-14, constitution 2.6.0) och 1.0.0 (2026-12-12, constitution 2.3.1).
