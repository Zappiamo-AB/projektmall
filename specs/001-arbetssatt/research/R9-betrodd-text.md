# R9. Betrodd text

Del av [research för 001-arbetssatt](../research.md).

**Beslut** (ägarens beslut 2026-12-30, #56 och #57):

1. **De betrodda avsändarna.** Ägaren och projektets app är betrodda för all text.
   `github-actions[bot]` är betrodd bara för en kommentar som börjar med en känd markör. Det
   gäller också radkommentarer i en granskning, så agentgranskningen börjar dem med
   `## Agentgranskning`. `dependabot[bot]` är inte betrodd, eftersom dess PR-texter citerar andra
   repons ändringsloggar. En avsändare räknas på sitt inloggningsnamn hos GitHub, inte på
   commitens författare, som går att förfalska. Listan och markörerna står i
   `config/betrodda.toml`, som projektet anpassar. Ett prov fäller om appen i
   `agent/projekt.json` saknas i listan. Konfliktkommentaren (`scripts/konflikter.py`) börjar
   med markören `<!-- projektmall-konflikt -->`.

   Verktygsbotar, till exempel CodeScenes och CodeQL:s, står i fältet `verktygsbotar`. De är inte
   betrodda, så deras text utelämnas, men de gör inte att agentgranskningen i CI hoppas över
   (punkt 7). Fältet får saknas, och då finns inga verktygsbotar. Ett felaktigt fält är ett fel.
2. **Skriptet.** Agenterna läser issues och PR:er med `scripts/betrodd_text.py`. Text från en
   avsändare som inte är betrodd ersätts med en rad som namnger avsändaren. Det gäller också
   titlar. Commit-meddelanden räknas som PR-författarens.
   - `issue <n>`: issuen med kommentarerna, det överordnade kortet och sub-issues.
   - `pr <n>`: PR:en med commits, kommentarer, granskningar och radkommentarer.
   - `lista`: öppna issues och PR:er med nummer och titel.
   - `granskas <n>`: om agentgranskningen i CI ska köras för PR:en (punkt 7). Svarskoden är 0
     när den ska köras och 3 när den ska hoppas över, med skälet på standard ut. Skälet namnger
     avsändarna men citerar aldrig deras text. Andra svarskoder är fel.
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
   PR:ens utcheckning och hooken skulle köra PR:ens kod. Där gäller punkt 7.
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
7. **Agentgranskningen i CI.** Arbetsflödet checkar ut `main` i `main-skript/`, och skriptet och
   listan körs därifrån, så att en PR inte kan ändra sin egen kontroll. Granskaren läser PR:en
   och issues med det skriptet. `gh pr view` och `gh issue view` är inte tillåtna för den.
   Granskningen körs eller hoppas över efter vem som har skrivit i PR:en:

   | Avsändare | Texten | Granskningen i CI |
   |---|---|---|
   | I `avsandare` | visas | körs |
   | I `med_markor`, inlägg med markör | visas | körs |
   | I `med_markor`, inlägg utan markör | utelämnas | körs |
   | I `verktygsbotar`, inlägg | utelämnas | körs |
   | I `med_markor` eller `verktygsbotar`, som PR:ens författare | utelämnas | hoppas över |
   | Alla andra, som PR:ens författare eller med ett inlägg | utelämnas | hoppas över |

   Ett inlägg är en kommentar, en granskning eller en radkommentar. Ett inlägg utan text, eller
   med bara blanksteg, räknas inte. I en issue som PR:en hänvisar till utelämnas text från den
   som inte är betrodd, men den påverkar inte om granskningen körs.

   När granskningen hoppas över får körningen en varning, och PR:en en kommentar som börjar med
   `## Agentgranskning hoppades över`, namnger avsändarna och hänvisar till `/granska-pr <n>` i en
   lokal session. Utan kommentaren syns bara en grön bock. Ett fel i kontrollen fäller steget, och
   då körs ingen granskning.

   En PR från en fork eller från Dependabot får ingen kommentar. GitHub skickar då inga
   hemligheter, och jobbets token får bara läsa. Kontrollen körs därför inte, utan körningen får
   en varning som nämner båda orsakerna, att inloggningen saknas eller att PR:en kommer från en
   fork eller Dependabot, och som hänvisar till `/granska-pr <n>`. Etiketten `granska-igen` tas
   bara bort när PR:ens gren finns i samma repo. På en PR från en fork ligger den kvar, eftersom
   token inte får ta bort den, och jobbet blir grönt (#67).

   **Granskningen och publiceringen är två jobb** (ägarens beslut 2027-01-01, #78). Granskaren
   publicerar inget själv.

   | | Jobbet `granska` | Jobbet `publicera` |
   |---|---|---|
   | AI | ja | nej |
   | `pull-requests` | `read` | `write` |
   | Övriga rättigheter | `contents`, `checks` och `statuses`: `read` | `contents: read` |
   | Gör | kontrollen av avsändarna, granskningen och loggen över kommandon | sammanfattningen, radkommentarerna, kommentaren om att granskningen hoppades över och borttagningen av `granska-igen` |

   - Granskaren läser PR:en, diffen, kontrollerna och issues som förut. `gh pr comment` och
     verktyget för radkommentarer är inte tillåtna för den.
   - Granskaren svarar enligt ett JSON-schema (`--json-schema`): `sammanfattning` är en text, och
     `radkommentarer` är en lista där varje post har `fil`, `rad` (ett heltal från 1) och `text`.
     Alla fält är obligatoriska, och listan får vara tom. Svaret är jobbets utdata `granskning`.
     Granskaren skriver det inte i en fil, så den behöver ingen skrivrätt.
   - Nycklarna maskeras innan svaret blir jobbets utdata. Steget `svaret` i `granska` kör
     `python3 -I main-skript/scripts/granskarens_kommandon.py --svaret <fil>` med action:ens
     `execution_file`. Skriptet läser `structured_output` i slutmeddelandet, maskerar varje text i
     det och skriver svaret som JSON på en rad på stdout. Steget lägger raden i `GITHUB_OUTPUT` och
     skriver den inte i loggen. Saknas svaret, eller går filen inte att tolka, ger skriptet
     svarskod 1 och ett felmeddelande utan filens innehåll, och `granska` blir rött. Action:ens
     egen utdata `structured_output` används inte i något steg eller någon jobbutdata. Det maskerade
     svaret syns i loggen för `publicera`, eftersom runnern skriver ut stegets `env`, också när inget
     publiceras. Därför maskeras nycklarna redan i `granska`.
   - `scripts/publicera_granskning.py <pr> <commit-sha>` från `main` läser svaret i
     miljövariabeln `GRANSKNING` och publicerar det. Jobbet `publicera` checkar bara ut `main`, i
     `main-skript/`, och kör ingen kod från PR:en.
   - Också det skriptet maskerar nycklar i samma format som i loggen (nedan), i all text, innan den
     skickas.
   - Radkommentarerna skickas först, en i taget, på PR:ens commit och den nya sidan av diffen.
     Varje radkommentar börjar med raden `## Agentgranskning`. Skriptet sätter dit den om den saknas.
   - En radkommentar som inte går att skicka, till exempel för att raden inte finns i diffen, läggs
     sist i sammanfattningen under rubriken `### Radkommentarer som inte gick att skicka`, med
     `fil:rad` och texten. Den fäller inte jobbet.
   - Sammanfattningen skickas sist, som en kommentar. Den börjar med
     `## Agentgranskning av <de sju första tecknen i commiten>`. Skriptet sätter dit rubriken om
     texten inte börjar med `## Agentgranskning av `.
   - GitHub tar emot högst 65 536 tecken i en kommentar. En längre text kortas och slutar med
     `*Texten är avkortad.*`. Hela svaret får vara högst omkring 128 kB, som är gränsen för en
     miljövariabel på Linux. Ett längre svar ger ett rött jobb, och inget publiceras.
   - Ett svar som inte går att tolka, inte följer schemat eller har en tom sammanfattning ger
     svarskod 1. Inget publiceras då. Går sammanfattningen inte att skicka blir svarskoden också 1.
     Felmeddelandet citerar inte svaret, eftersom loggen är publik. Är `granska` grönt och
     granskningen inte hoppades över, men utdatan `granskning` är tom, blir `publicera` också rött.
     Appens PR som hoppas över för att isoleringen saknas räknas som överhoppad. Den får bara
     varningen i körningen, ingen kommentar.
   - Har granskaren misslyckats är `granska` rött och inget publiceras. Etiketten `granska-igen`
     tas ändå bort, också när publiceringen misslyckas.
   - `publicera` körs inte för en PR från en fork, eller när `granska` inte har startat.

   Körningens logg visar vilka kommandon granskaren använde och vilka som nekades (#70).
   `scripts/granskarens_kommandon.py <fil>`, också det från `main-skript/`, läser filen som
   action:en lämnar som `execution_file` och skriver en rad per anrop:
   `använt: <verktyg> <uppgift>` eller `nekat: <verktyg> <uppgift>`, i den ordning anropen gjordes.
   Skriptet startas med `python3 -I`, så att Python inte letar efter moduler i skriptets egen
   katalog. Steget körs efter granskaren, och en fil som har hamnat där ska inte kunna läsas in.
   Sist står antalen: `Använda: <antal>. Nekade: <antal>.` Nekade är anropen i slutmeddelandets
   `permission_denials`, och ett nekat anrop räknas inte som använt. Saknas slutmeddelandet, för
   att körningen avbröts, står det `Nekade: okänt, slutmeddelandet saknas.` i stället för antalet.
   Ett nekat anrop som bara finns i `permission_denials` skrivs efter de andra och räknas som
   nekat.

   | Verktyg | Uppgiften |
   |---|---|
   | `Bash` | kommandots första rad som inte är tom |
   | `Read` | `file_path` |
   | `Grep`, `Glob` | `pattern`, och efter ett blanksteg `path`, om den finns |
   | Övriga | ingen, bara verktygets namn |

   - Verktygens svar, granskarens meddelanden och prompten skrivs aldrig ut. Text som granskaren
     skriver på kommandots första rad, till exempel efter `--body`, syns som en del av kommandot.
   - Nycklar i formaten från GitHub (`ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_`, `github_pat_`),
     Anthropic (`sk-ant-`), AWS (`AKIA`, `ASIA`) och Slack (`xoxb-` med flera) och JWT ersätts med
     `[MASKERAD]`, också hela nyckeln när GitHubs `ghs_` slutar med en JWT. Det görs före
     avkortningen, eftersom GitHubs egen maskning inte känner igen en avkortad nyckel.
   - Uppgiften kortas till högst 200 tecken, inklusive `…` som den då slutar med. Radbrytningar
     och andra styrtecken i den blir blanksteg.
   - Raderna står mellan `::stop-commands::<slumpad markör>` och `::<markör>::`, så att ett
     kommando inte kan styra runnern. Markören är ny för varje körning.
   - En fil som saknas eller inte går att tolka ger svarskod 1 och ett felmeddelande utan filens
     innehåll. Steget fäller inte jobbet. Det körs också när granskaren har misslyckats, men inte
     när det saknas en fil att läsa.
   - Oväntade delar i en giltig lista hoppas över, och resten visas. Ett anrop med oväntad uppgift
     visas utan den. Ett nekat anrop räknas alltid, och utan läsbart namn visas det som
     `okänt verktyg`.

   Action:ens egna val `show_full_output` och `display_report` används inte, eftersom de också
   visar verktygens svar (`action.yml` i den låsta versionen varnar för båda).

   Skyddet gäller skriptet och listan, inte arbetsflödet. `agentgranskning.yml` tas från PR:en, så
   den som har skrivrätt i repot kan ändra kontrollen i en gren. En PR som ändrar arbetsflödet
   granskas därför manuellt (`CLAUDE.md`, *Verktyg*), också när granskaren har körts i CI. En PR från en
   fork får inga hemligheter.

   Priset är att en främling kan stoppa granskningen i CI med en kommentar. Den lokala
   granskningen går att köra ändå.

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
  stoppar arbetet. Agentgranskningen i CI hoppas ändå över (punkt 7), eftersom den har en lokal
  ersättare.
- *Läsa kommandot exakt som skalet, som i DJ Piggvar*: mycket kod i ett skyddsräcke, och ändå
  hål.
- *Radkommentarer från `github-actions[bot]` utan markör, som i DJ Piggvar*: ett undantag till
  att underhålla, och granskaren kan skriva markören.
