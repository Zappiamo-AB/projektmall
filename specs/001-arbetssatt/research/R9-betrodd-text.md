# R9. Betrodd text

Del av [research för 001-arbetssatt](../research.md).

**Beslut** (ägarens beslut 2026-12-30, #56):

1. **De betrodda avsändarna.** Ägaren och projektets app är betrodda för all text.
   `github-actions[bot]` är betrodd bara för en kommentar som börjar med en känd markör. Det
   gäller också radkommentarer i en granskning, så agentgranskningen börjar dem med
   `## Agentgranskning`. `dependabot[bot]` är inte betrodd, eftersom dess PR-texter citerar andra
   repons ändringsloggar. En avsändare räknas på sitt inloggningsnamn hos GitHub, inte på
   commitens författare, som går att förfalska. Listan och markörerna står i
   `config/betrodda.toml`, som projektet anpassar. Ett prov fäller om appen i
   `agent/projekt.json` saknas i listan.
2. **Skriptet.** Agenterna läser issues och PR:er med `scripts/betrodd_text.py`. Text från en
   avsändare som inte är betrodd ersätts med en rad som namnger avsändaren. Det gäller också
   titlar. Commit-meddelanden räknas som PR-författarens.
   - `issue <n>`: issuen med kommentarerna, det överordnade kortet och sub-issues.
   - `pr <n>`: PR:en med commits, kommentarer, granskningar och radkommentarer.
   - `lista`: öppna issues och PR:er med nummer och titel.
   - `kort <n>` och `status <n>`: bara id:t och statusen för issuens kort på projektboarden,
     så att efterarbetaren kan flytta ett kort och läsa tillbaka statusen. Boardens ägare och
     nummer står i `config/betrodda.toml`, och utan dem svarar kommandona med ett fel.
3. **Hooken.** En `PreToolUse`-hook nekar de vanliga vägarna till sådan text och hänvisar till
   skriptet:
   - `gh issue` och `gh pr` med `view`, `list` och `status`, utan `--json`, med ett textfält
     eller med `--comments`. Flaggor före underkommandot, som `gh pr -R <repo> view`, ändrar
     inte svaret.
   - `gh status`, `gh search`, `gh discussion`, `gh project item-list` och
     `gh project item-view`.
   - `gh run list` utan `--json`, och fältet `displayTitle`, eftersom körningens titel är
     PR:ens.
   - `gh api` som läser en ändpunkt med issues, PR:er, diskussioner, kommentarer, granskningar,
     händelser, aviseringar, sökning, boardens kort, körningar eller GraphQL, och `gh api` som
     skriver dit utan `--silent` eller `--jq`, eftersom GitHub svarar med hela objektet. GraphQL
     nekas alltid, eftersom en skrivning där också kan läsa. `DELETE` räknas som en skrivning,
     eftersom till exempel *Remove sub-issue* svarar med issuen.
   - `WebFetch`, `curl` och `wget` mot samma sidor och ändpunkter.
4. **Hooken tolkar inte hela skalet.** Ett enkelt kommando prövas ord för ord, och `gh` inom
   citattecken är då bara text. Har kommandot något som kan gömma ett annat kommando, till exempel
   `$(…)`, backtick, en heredoc, `eval`, `bash -c`, ett rör till ett skal eller en kommentar
   (`#`), tillåts det bara om varje `gh` i texten följs av en känd tillåten form. Det som inte går
   att läsa nekas, till exempel ett öppet citattecken eller en ändpunkt med en variabel, också vid
   en skrivning. Falska träffar är priset, till exempel en heredoc som nämner `gh pr view`. Texten
   skrivs då i en fil (`--body-file`, `git commit -F`). Ett kommando utan `gh`, `curl` och `wget`
   prövas inte.
5. **Inkopplingen.** Hooken står i `.claude/settings.json` och gäller huvudsessionen och
   subagenterna. Kraschar den nekas anropet. I en autonom session gör `scripts/agentskydd.py`
   samma kontroll från klonen av `main`, så att en gren inte kan ändra den, och listan, skriptet
   och hooken hör till den skyddade kärnan (R6). Hooken körs inte i CI, där arbetskatalogen är
   PR:ens utcheckning och hooken skulle köra PR:ens kod.
6. **Hooken är ett skyddsräcke mot misstag, inte en gräns.** Kända rester:
   - Kod, filer och diffar i en PR, och loggar från CI, läses ofiltrerade. Det gör också
     commit-meddelanden som läses med `git log` eller `gh api …/commits/<sha>`.
   - Hooken prövar inte vad `--jq` väljer ut ur svaret på en skrivning, eller flaggor som
     står efter en `$(…)`.
   - Webbläsare, MCP-servrar och andra klienter prövas inte.
   - Actions-sidorna på github.com, som visar körningarnas titlar, prövas inte.
   - Ett kommando som byggs ihop så att `gh` inte syns, eller som står i ett skript, prövas inte.
     Detsamma gäller text som ett annat program än ett skal kör, till exempel `python3 -c`,
     `node -e`, `perl -e`, `env -S` och `ssh`.
   - Den som har skrivrätt i repot kan redigera en betrodd avsändares text.
   - Agentgranskningen i CI läser PR:en med `gh pr view` tills #57 är klar. Konfliktkommentaren
     saknar också markör till dess och utelämnas.

**Motivering**: Repona är publika (R7), så vem som helst kan skriva en issue eller kommentar som
en agent läser. Regeln att sådan text är data (R7 punkt 6) är bara en instruktion, och den prövas
först när texten redan står i agentens kontext. Med skriptet kommer texten aldrig dit. En
markör krävs för `github-actions[bot]`, eftersom ett arbetsflöde kan skriva text som kommer från
en PR.

Utformningen kommer från DJ Piggvar (Zappiamo-AB/dj-piggvar#160, #176, #190, #199 och #225). Där
växte hooken till en tolk för skalet, och varje granskning hittade ett nytt skrivsätt som den
läste fel. Här nekas i stället det som inte är enkelt.

**Alternativ som övervägdes**:

- *Bara en regel i `CLAUDE.md`*: inget tekniskt stöd.
- *Neka hela läsningen när en obetrodd avsändare finns*: en enda kommentar från en främling
  stoppar arbetet.
- *Läsa kommandot exakt som skalet, som i DJ Piggvar*: mycket kod i ett skyddsräcke, och ändå
  hål.
- *Radkommentarer från `github-actions[bot]` utan markör, som i DJ Piggvar*: ett undantag till
  att underhålla, och granskaren kan skriva markören.
