"""Hooken som nekar andra läsvägar än skriptet för betrodd text (beslut R9 punkt 3, 4 och 6).

`skal_att_neka(anrop)` i `scripts/betrodd_hook.py` ger skälet att neka ett anrop, eller `None`
när det tillåts. `scripts/betrodd_text.py hook` är samma prövning som `PreToolUse`-hook: anropet
kommer som JSON på standard in och svaret är 0 (tillåt) eller 2 (neka, med skälet på standard
fel).

Hooken läser inte kommandot exakt som skalet. Ett enkelt kommando prövas ord för ord. Har det
något som kan gömma ett annat kommando tillåts det bara om varje `gh` följs av en känd tillåten
form. Hooken är ett skyddsräcke mot misstag, och de kända resterna har ett eget prov sist.
"""

import builtins
import json
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from betrodd_hook import skal_att_neka

ROT = Path(__file__).resolve().parents[2]
SKRIPTET = "scripts/betrodd_text.py"
TILLAT = 0
NEKA = 2

REPOT = "repos/o/r"
API = "https://api.github.com"
SIDAN = "https://github.com/o/r"


def bash(kommando: str) -> dict[str, Any]:
    return {"tool_name": "Bash", "tool_input": {"command": kommando}}


def webfetch(adress: str) -> dict[str, Any]:
    return {"tool_name": "WebFetch", "tool_input": {"url": adress, "prompt": "Sammanfatta."}}


def nekas_som_lasning(anrop: dict[str, Any]) -> bool:
    """Sant om anropet nekas och skälet hänvisar till skriptet."""
    return SKRIPTET in (skal_att_neka(anrop) or "")


def nekas_som_skrivning(kommando: str) -> bool:
    """Sant om kommandot nekas och skälet nämner flaggorna som gör svaret tyst."""
    skalet = skal_att_neka(bash(kommando)) or ""
    return "--silent" in skalet and "--jq" in skalet


# --- Punkt 3: gh issue, gh pr, gh search och gh project -------------------------------------

LASNINGAR_MED_GH = [
    # Utan --json.
    "gh issue view 5",
    "gh issue list",
    "gh issue ls",
    "gh issue status",
    "gh pr view 5",
    "gh pr view",
    "gh pr list --state open --limit 5",
    "gh pr ls",
    "gh pr status",
    # Med ett textfält.
    "gh pr view 5 --json title",
    "gh pr view 5 --json=title",
    'gh pr view 5 --json "title"',
    "gh pr view 5 --json body",
    "gh pr view 5 --json comments",
    "gh pr view 5 --json reviews",
    "gh pr view 5 --json latestReviews",
    "gh pr view 5 --json commits",
    "gh pr view 5 --json number,title",
    "gh pr view 5 --json number --json title",
    "gh pr view 5 --json title --jq .title",
    "gh pr list --json number,title",
    "gh pr status --json title",
    "gh issue view 5 --json title,body",
    "gh issue list --json=number,title",
    # Med --comments, också i kort form och tillsammans med ett tillåtet fält.
    "gh issue view 5 --comments",
    "gh pr view 5 --comments",
    "gh pr view 5 --json number --comments",
    "gh pr view 5 --json number -c",
    # Flaggor före underkommandot.
    "gh pr -R o/r view 5",
    "gh pr --repo o/r view 5",
    "gh issue --repo=o/r list",
    "gh -R o/r issue view 5",
    "gh --repo o/r pr list",
    "gh --repo=o/r pr view 5",
    "gh pr view -R o/r 5",
    # Sökningen och korten på boarden.
    "gh search issues konflikt --repo o/r",
    "gh search prs konflikt",
    "gh search issues konflikt --json number",
    "gh project item-list 1 --owner o",
    "gh project item-list 1 --owner o --format json",
    "gh project item-view 1 --owner o --id PVTI_x",
    # Översikten över egna issues, PR:er och omnämnanden.
    "gh status",
    "gh status --org o",
    # Körningarnas titlar är PR:ens titel eller commit-meddelandet.
    "gh run list",
    "gh run list --limit 5",
    "gh run list --json displayTitle",
    "gh run list --json databaseId,displayTitle",
    "gh run view 123 --json displayTitle",
    # Diskussionerna.
    "gh discussion list",
    "gh discussion view 5",
]

LASNINGAR_I_ANDRA_SKRIVSATT = [
    "/usr/bin/gh issue view 5",
    "/opt/homebrew/bin/gh pr list",
    "GH_PAGER= gh pr view 5",
    "GH_PAGER=cat NO_COLOR=1 gh issue view 5",
    'GH_REPO="o/r" gh issue list',
    'gh "issue" view 5',
    "gh issue 'view' 5",
    "gh issue \\\n  view 5",
    "cd /tmp && gh pr view 5",
    "gh pr view 5 | head -20",
    "gh pr view 5 2>/dev/null",
    "gh pr view 5 > pr.txt",
    "git status; gh issue view 5",
    "gh issue list;echo klart",
    "test -f x || gh issue view 5",
    "echo klart & gh issue view 5",
    'echo "a; b"\ngh pr view 5',
    # Ett tillåtet kommando, eller dess flaggor, gäller inte för ett annat led i kedjan.
    "gh pr checks 5 && gh pr view 5",
    "gh pr view 5 --json number; gh pr view 5",
    "gh pr view 5 && echo --json number",
]

VANLIGA_KOMMANDON = [
    "gh pr checks 5",
    "gh pr checks 5 --watch 2>&1 | tail -5",
    "gh pr diff 5 --name-only",
    "gh pr create --draft --title 'fix(001): x' --body-file f.md",
    "gh pr create \\\n  --draft \\\n  --body-file f.md",
    "gh pr edit 5 --body-file f.md",
    "gh pr edit 5 --add-label granska-igen",
    "gh pr comment 5 --body-file f.md",
    "gh pr ready 5",
    "gh issue create --title Fel --body-file f.md",
    "gh issue comment 5 --body-file f.md",
    "gh issue edit 5 --add-label bug",
    "gh run list --json databaseId,status,conclusion,workflowName",
    "gh run view 123",
    "gh run view 123 --log-failed",
    "gh run watch 123",
    "gh label list",
    "gh label create konflikt",
    "gh project item-edit --id PVTI_x --project-id PVT_x --field-id F --text Review",
    "gh project field-list 1 --owner o --format json",
    "gh repo view",
    "gh auth status",
    "gh --version",
    "python3 scripts/betrodd_text.py issue 5",
    "python3 scripts/betrodd_text.py pr 5 | head -50",
    # Samma skrivsätt som nekas ovan, med en form som inte läser andras text.
    "gh pr -R o/r checks 5",
    "gh -R o/r pr checks 5",
    "/usr/bin/gh pr checks 5",
    "GH_PAGER= gh pr checks 5",
    "cd /tmp && gh pr checks 5; gh pr diff 5",
]

LASNINGAR_UTAN_TEXTFALT = [
    "gh pr view 5 --json number",
    "gh pr view 5 --json=number",
    "gh pr view 5 --json number,headRefName,isDraft",
    "gh pr view 5 --json state,author --jq .state",
    "gh pr view $NUMMER --json number",
    "gh pr list --json number,state",
    "gh pr status --json number",
    "gh issue view 5 --json number,state",
    "gh issue list --json number --limit 5",
    "gh -R o/r issue view 5 --json number",
    "gh pr -R o/r view 5 --json number",
]


@pytest.mark.parametrize("kommando", LASNINGAR_MED_GH + LASNINGAR_I_ANDRA_SKRIVSATT)
def test_gh_som_laser_andras_text_nekas(kommando: str) -> None:
    assert nekas_som_lasning(bash(kommando))


@pytest.mark.parametrize("kommando", VANLIGA_KOMMANDON + LASNINGAR_UTAN_TEXTFALT)
def test_gh_som_inte_laser_andras_text_tillats(kommando: str) -> None:
    assert skal_att_neka(bash(kommando)) is None


# --- Punkt 3: gh api ------------------------------------------------------------------------

ANDPUNKTER_MED_TEXT = [
    f"{REPOT}/issues",
    f"{REPOT}/issues/5",
    f"/{REPOT}/issues/5",
    f"{API}/{REPOT}/issues/5",
    "repos/{owner}/{repo}/issues/5",
    f'"{REPOT}/issues?state=open"',
    f"{REPOT}/issues/5/comments",
    f"{REPOT}/issues/comments/34",
    f"{REPOT}/issues/5/events",
    f"{REPOT}/issues/5/timeline",
    f"{REPOT}/pulls",
    f"{REPOT}/pulls/5",
    f"/{REPOT}/pulls/5",
    f"{API}/{REPOT}/pulls/5",
    f"{REPOT}/pulls/5/comments",
    f"{REPOT}/pulls/5/reviews",
    f"{REPOT}/pulls/5/commits",
    f"{REPOT}/comments/34",
    f"{REPOT}/commits/abc123/comments",
    f"{REPOT}/events",
    "users/octocat/events",
    "notifications",
    "/notifications",
    f"{REPOT}/notifications",
    '"search/issues?q=repo:o/r"',
    "/search/issues",
    # Korten på boarden, körningarnas titlar och diskussionerna.
    "orgs/o/projectsV2/1/items",
    "orgs/o/projectsV2/1/items/34",
    "users/o/projectsV2/1/items",
    "users/o/projectsV2/1/items/34",
    f"{API}/orgs/o/projectsV2/1/items",
    f"{REPOT}/actions/runs",
    f"{REPOT}/actions/runs/1",
    f"{REPOT}/actions/workflows/ci.yml/runs",
    f"{REPOT}/discussions",
]

LASNINGAR_MED_GH_API = [
    f"gh api --paginate {REPOT}/issues/5/comments",
    f"gh api -H 'Accept: application/json' {REPOT}/issues/5",
    f"gh api -X GET {REPOT}/issues -f state=open",
    f"gh api -XGET {REPOT}/issues -f state=open",
    f"gh api --method=GET {REPOT}/issues -f state=open",
    f"gh api {REPOT}/issues/5 --jq .title",
    f"gh api {REPOT}/issues/5 --jq .number",
    f"GH_PAGER= gh api {REPOT}/issues/5 | head",
    "gh api graphql -f query='{ viewer { login } }'",
    "gh api graphql -f query='{ viewer { login } }' --jq .data",
    "gh api /graphql --input fraga.json",
    f"gh api {API}/graphql --input fraga.json",
    # GraphQL nekas alltid, eftersom en skrivning där också kan läsa.
    "gh api graphql -f query='mutation { x }' --silent",
    "gh api graphql -f query='mutation { x }' --jq .data",
    "gh api -X POST graphql -f query='mutation { x }' --silent",
    "gh api /graphql --input mutation.json --silent",
]

GH_API_UTAN_TEXT = [
    f"gh api {REPOT}",
    f"gh api {REPOT}/commits/abc123/check-runs",
    f"gh api /{REPOT}/commits/abc123/check-runs --jq '.check_runs[].name'",
    f"gh api -H 'Accept: application/json' {REPOT}/rulesets",
    f"gh api {API}/{REPOT}/rulesets",
    f"gh api -X POST {REPOT}/rulesets --input regler.json",
    f"gh api {REPOT}/rulesets --jq .issues",
    "gh api users/octocat",
    "gh api user",
    f"gh api -X DELETE {REPOT}/rulesets/1",
    "gh api orgs/o/projectsV2/1/fields",
    f"gh api {REPOT}/actions/runs/1/jobs",
    f"gh api -X POST {REPOT}/actions/runs/1/rerun",
]


@pytest.mark.parametrize("andpunkt", ANDPUNKTER_MED_TEXT)
def test_gh_api_som_laser_en_andpunkt_med_andras_text_nekas(andpunkt: str) -> None:
    assert nekas_som_lasning(bash(f"gh api {andpunkt}"))


@pytest.mark.parametrize("kommando", LASNINGAR_MED_GH_API)
def test_gh_api_som_laser_andras_text_nekas_med_alla_flaggor(kommando: str) -> None:
    assert nekas_som_lasning(bash(kommando))


@pytest.mark.parametrize("kommando", GH_API_UTAN_TEXT)
def test_gh_api_som_inte_svarar_med_andras_text_tillats(kommando: str) -> None:
    assert skal_att_neka(bash(kommando)) is None


SKRIVNINGAR = [
    f"gh api -X POST {REPOT}/issues/5/comments -f body=x",
    f"gh api -XPOST {REPOT}/issues/5/comments -f body=x",
    f"gh api -X=POST {REPOT}/issues/5/comments -f body=x",
    f"gh api --method POST {REPOT}/issues -f title=x",
    f"gh api --method=POST {REPOT}/issues -f title=x",
    f"gh api -X PATCH {REPOT}/pulls/5 -f title=x",
    f"gh api -XPATCH {API}/{REPOT}/pulls/5 -f title=x",
    f"gh api -X PUT /{REPOT}/issues/5/labels --input etiketter.json",
    f"gh api {REPOT}/pulls/5 -f title=x -X PATCH",
    # Fält eller indata utan metod ger en POST.
    f"gh api {REPOT}/issues/5/comments -f body=x",
    f"gh api {REPOT}/issues/5/comments -F body=@f.md",
    f"gh api {REPOT}/issues/5/comments --field body=@f.md",
    f"gh api {REPOT}/issues/5/comments --raw-field=body=x",
    f"gh api {REPOT}/issues/5/comments --input f.json",
    f"gh api -X POST {REPOT}/pulls -f title='fix(001): a; b && c | d'",
    # DELETE är också en skrivning, och GitHub kan svara med hela objektet.
    f"gh api -X DELETE {REPOT}/issues/comments/34",
    f"gh api -XDELETE {REPOT}/issues/5/labels/konflikt",
    f"gh api --method=DELETE {REPOT}/pulls/comments/34",
    f"gh api -X DELETE {REPOT}/issues/5/sub_issue -F sub_issue_id=6",
]

TYSTA_SVAR = ["--silent", "--jq .number", "--jq=.number", "-q .number"]


@pytest.mark.parametrize("kommando", SKRIVNINGAR)
def test_gh_api_som_skriver_utan_tyst_svar_nekas(kommando: str) -> None:
    assert nekas_som_skrivning(kommando)


@pytest.mark.parametrize("svaret", TYSTA_SVAR)
@pytest.mark.parametrize("kommando", SKRIVNINGAR)
def test_gh_api_som_skriver_med_tyst_svar_tillats(kommando: str, svaret: str) -> None:
    assert skal_att_neka(bash(f"{kommando} {svaret}")) is None


@pytest.mark.parametrize(
    "kommando",
    [
        f"gh api {REPOT}/issues -f title=x && echo --silent",
        f"gh api {REPOT}/issues -f title=x -f body='kör med --silent'",
    ],
)
def test_tyst_svar_raknas_bara_som_flagga_i_samma_kommando(kommando: str) -> None:
    assert nekas_som_skrivning(kommando)


def test_skalet_sager_var_flaggan_ska_sta_nar_texten_kommer_ur_en_substitution() -> None:
    """Hooken läser inte orden efter `$(…)`, så skälet säger hur kommandot skrivs i stället."""
    kommando = f"gh api {REPOT}/issues/5/comments -F body=$(cat x) --silent"

    skalet = skal_att_neka(bash(kommando)) or ""

    assert nekas_som_skrivning(kommando)
    assert "före" in skalet and "$(…)" in skalet
    assert "-F body=@<fil>" in skalet


# --- Punkt 3: WebFetch, curl och wget -------------------------------------------------------

ADRESSER_MED_TEXT = [
    f"{SIDAN}/issues",
    f"{SIDAN}/issues/5",
    f"{SIDAN}/issues/5#issuecomment-34",
    f"{SIDAN}/issues?q=is%3Aopen",
    f"{SIDAN}/pulls",
    f"{SIDAN}/pull/5",
    "http://github.com/o/r/pull/5",
    "https://www.github.com/o/r/pull/5",
    "https://GitHub.com/o/r/issues/5",
    "https://github.com/notifications",
    "https://github.com/search?q=konflikt&type=issues",
    "https://github.com/orgs/o/projects/1",
    "https://github.com/orgs/o/discussions/5",
    f"{SIDAN}/discussions/5",
    f"{API}/{REPOT}/issues/5",
    f"{API}/{REPOT}/pulls/5/reviews",
    f"{API}/{REPOT}/issues/5/comments",
    f"{API}/{REPOT}/events",
    f"{API}/notifications",
    f"{API}/search/issues?q=konflikt",
    f"{API}/graphql",
]

ADRESSER_UTAN_TEXT = [
    SIDAN,
    f"{SIDAN}/blob/main/README.md",
    f"{SIDAN}/releases/download/v1/r.tar.gz",
    f"{API}/{REPOT}/commits/abc123/check-runs",
    "https://raw.githubusercontent.com/o/r/main/README.md",
    "https://docs.github.com/en/rest/issues/comments",
    "https://example.com/issues/5",
]

HAMTNINGAR = [
    "curl '{}'",
    'curl -sSL -H "Accept: text/html" "{}"',
    "curl --silent '{}' | head",
    "/usr/bin/curl '{}'",
    "cd /tmp && wget -qO- '{}'",
]


@pytest.mark.parametrize("adress", ADRESSER_MED_TEXT)
def test_webfetch_av_en_sida_med_andras_text_nekas(adress: str) -> None:
    assert nekas_som_lasning(webfetch(adress))


@pytest.mark.parametrize("adress", ADRESSER_UTAN_TEXT)
def test_webfetch_av_andra_sidor_tillats(adress: str) -> None:
    assert skal_att_neka(webfetch(adress)) is None


@pytest.mark.parametrize("hamtning", HAMTNINGAR)
@pytest.mark.parametrize("adress", ADRESSER_MED_TEXT)
def test_curl_och_wget_mot_en_sida_med_andras_text_nekas(adress: str, hamtning: str) -> None:
    assert nekas_som_lasning(bash(hamtning.format(adress)))


@pytest.mark.parametrize("hamtning", HAMTNINGAR)
@pytest.mark.parametrize("adress", ADRESSER_UTAN_TEXT)
def test_curl_och_wget_mot_andra_sidor_tillats(adress: str, hamtning: str) -> None:
    assert skal_att_neka(bash(hamtning.format(adress))) is None


# --- Punkt 4: gh inom citattecken i ett enkelt kommando är text -----------------------------

GH_SOM_TEXT = [
    'grep -rn "gh pr view" docs',
    "grep -rn 'gh pr view' docs | head",
    'git commit -m "gh issue view nekas"',
    'git commit -m "docs: a; gh issue view 5"',
    'echo "gh issue view 5" > rad.txt',
    'gh pr comment 5 --body "gh pr view nekas nu"',
    # `#` inom citattecken eller inne i ett ord är ingen kommentar.
    'git commit -m "Se #7: gh pr view nekas"',
    "git commit -m '#7 gh pr view nekas'",
    'echo sida#7 "gh pr view 5"',
]


@pytest.mark.parametrize("kommando", GH_SOM_TEXT)
def test_gh_inom_citattecken_i_ett_enkelt_kommando_tillats(kommando: str) -> None:
    assert skal_att_neka(bash(kommando)) is None


# --- Punkt 4: det som kan gömma ett annat kommando ------------------------------------------
# `{}` ersätts med ett gh-kommando. Samma konstruktion nekas med en läsning och tillåts med en
# känd tillåten form.

KONSTRUKTIONER = [
    pytest.param('bash -c "{}"', id="bash-c"),
    pytest.param("sh -c '{}'", id="sh-c"),
    pytest.param('/bin/zsh -lc "{}"', id="zsh-lc-med-sokvag"),
    pytest.param("eval {}", id="eval"),
    pytest.param('eval "{}"', id="eval-med-citattecken"),
    pytest.param('echo "{}" | bash', id="ror-till-bash"),
    pytest.param("echo '{}' | sh -s", id="ror-till-sh"),
    pytest.param("X=$({})", id="dollarparentes"),
    pytest.param('echo "$({})"', id="dollarparentes-i-citattecken"),
    pytest.param("echo `{}`", id="backtick"),
    pytest.param('echo "`{}`"', id="backtick-i-citattecken"),
    pytest.param("cat <({})", id="processubstitution"),
    pytest.param("bash <<EOF\n{}\nEOF", id="heredoc-till-bash"),
    pytest.param("cat <<'EOF' > f.md\n{}\nEOF", id="heredoc-till-en-fil"),
    pytest.param('bash <<< "{}"', id="har-strang"),
    pytest.param("echo 5 | xargs {}", id="xargs"),
    pytest.param("echo $'a\\tb'; {}", id="ansi-c-citat-fore"),
    pytest.param("eval $'{}'", id="ansi-c-citat-runt"),
    pytest.param("({})", id="subskal"),
    pytest.param("for n in 5 6; do {}; done", id="slinga"),
    pytest.param("if true; then {}; fi", id="villkor"),
    pytest.param("env {}", id="env"),
]

LASNINGAR_SOM_GOMS = [
    "gh issue view 5",
    "gh status",
    "gh run list",
    "gh run list --json displayTitle",
    "gh pr view 5 --json number,title",
    f"gh api {REPOT}/issues/5",
]

TILLATNA_SOM_GOMS = [
    "gh pr checks 5",
    "gh pr view 5 --json number",
    "gh run list --json databaseId,status",
    f"gh api {REPOT}/commits/abc123/check-runs",
    f"gh api -X POST {REPOT}/issues -f title=x --jq .number",
]


@pytest.mark.parametrize("gomt", LASNINGAR_SOM_GOMS)
@pytest.mark.parametrize("konstruktion", KONSTRUKTIONER)
def test_en_lasning_som_goms_nekas(konstruktion: str, gomt: str) -> None:
    assert nekas_som_lasning(bash(konstruktion.format(gomt)))


@pytest.mark.parametrize("konstruktion", KONSTRUKTIONER)
def test_en_skrivning_utan_tyst_svar_som_goms_nekas(konstruktion: str) -> None:
    gomt = f"gh api -X PATCH {REPOT}/issues/5 -f title=x"

    assert nekas_som_skrivning(konstruktion.format(gomt))


@pytest.mark.parametrize("gomt", TILLATNA_SOM_GOMS)
@pytest.mark.parametrize("konstruktion", KONSTRUKTIONER)
def test_en_kand_tillaten_form_som_goms_tillats(konstruktion: str, gomt: str) -> None:
    assert skal_att_neka(bash(konstruktion.format(gomt))) is None


def med_heredoc(texten: str) -> str:
    """`gh pr create` med texten i en heredoc, som agenterna brukar skriva den."""
    return f"gh pr create --draft --body \"$(cat <<'EOF'\n{texten}\nEOF\n)\""


BLANDADE_KOMMANDON_SOM_NEKAS = [
    # Ett tillåtet gh räcker inte. Varje gh i texten prövas.
    "X=$(gh pr checks 5) && gh pr view 5",
    'gh pr comment 5 --body "$(gh issue view 6)"',
    'bash -c "gh pr checks 5; gh issue view 5"',
    "echo 5 | xargs -n1 gh issue view",
    # Falska träffar som R9 räknar med.
    med_heredoc("Hooken nekar gh pr view 5."),
    'git commit -m "gh issue view nekas $(date)"',
    "cat <<'EOF' > f.md\nInstallera gh innan du börjar.\nEOF",
    # Ord som skalet gör om till en läsning.
    "gh issue $'view' 5",
    "gh issue $'\\x76iew' 5",
    "echo $'\\'' ; gh pr view 5 #'",
    # Citattecken i en kommentar får inte göra kommandot mellan dem till text.
    "echo x # don't\ngh pr view 5\n: # don't",
    'echo x #"\ngh pr view 5\n: #"',
    "gh pr checks 5 # inte gh pr view 5",
]

BLANDADE_KOMMANDON_SOM_TILLATS = [
    "ID=$(gh pr view 5 --json number)",
    'echo "$(gh pr view 5 --json number --jq .number)"',
    f'ID=$(gh api -X POST {REPOT}/pulls -f title="fix: x" --jq .number)',
    'gh pr comment 5 --body "$(cat f.md)"',
    med_heredoc("## Delmoment\n\nHooken är klar, och 'make check' är grön."),
    med_heredoc("It doesn't read the text."),
    med_heredoc("Kontrollera med gh pr checks 5"),
    "for n in 5 6; do gh pr checks $n; done",
    "X=$(curl -s https://example.com/status)",
    "gh pr checks 5 # kontrollerna",
    "# kontrollerna\ngh pr checks 5",
    'gh issue comment 5 --body "Se #7"',
]


@pytest.mark.parametrize("kommando", BLANDADE_KOMMANDON_SOM_NEKAS)
def test_varje_gh_i_ett_sammansatt_kommando_provas(kommando: str) -> None:
    assert skal_att_neka(bash(kommando)) is not None


@pytest.mark.parametrize("kommando", BLANDADE_KOMMANDON_SOM_TILLATS)
def test_sammansatta_kommandon_med_bara_tillatna_former_tillats(kommando: str) -> None:
    assert skal_att_neka(bash(kommando)) is None


@pytest.mark.parametrize(
    "kommando",
    [
        f'bash -c "curl {API}/{REPOT}/issues/5"',
        f"X=$(curl -s {API}/{REPOT}/issues/5)",
        f"echo `wget -qO- {SIDAN}/pull/5`",
    ],
)
def test_curl_och_wget_som_goms_nekas(kommando: str) -> None:
    assert nekas_som_lasning(bash(kommando))


# --- Punkt 4: det som inte går att läsa nekas, och kommandon utan gh prövas inte ------------

OLASLIGA_KOMMANDON = [
    'gh pr checks 5 "',
    "gh pr checks 5 '",
    "echo 'öppet; gh pr checks 5",
    "gh pr checks 5 # don't",
    f"gh api {REPOT}/$X/5",
    f'gh api "{REPOT}/$X/5"',
    f"gh api {REPOT}/${{X}}/5",
    "gh api $ADRESS",
    f"gh api {REPOT}/commits/$SHA/check-runs",
    # Också en skrivning med tyst svar.
    f"gh api -X POST {REPOT}/issues/$N/comments -F body=@f.md --silent",
    f"gh api -X PATCH {REPOT}/pulls/$N -f title=x --jq .number",
    "gh api -X POST $R/pulls -f title=x --jq .number",
    f'gh api "{REPOT}/issues/${{N}}/comments" -f body=x --silent',
    "gh pr $X 5",
    "gh $X view 5",
    'gh pr view 5 --json "$FALT"',
    f'curl "{API}/{REPOT}/$X/5"',
]

KOMMANDON_UTAN_GH = [
    "git status",
    "echo 'öppet citattecken",
    'eval "$KOMMANDO"',
    'bash -c "$(cat skript.txt)"',
    "echo $'\\''",
    "cat <<EOF\nPiggvar's issue view 5\nEOF",
    "python3 - <<'EOF'\nprint('repos/o/r/issues/5')\nEOF",
    "X=$(git remote get-url github)",
    'echo "$(git log --grep=high)" | bash',
    f"echo {SIDAN}/issues/5",
    "",
]


@pytest.mark.parametrize("kommando", OLASLIGA_KOMMANDON)
def test_kommandon_som_inte_gar_att_lasa_nekas(kommando: str) -> None:
    assert skal_att_neka(bash(kommando)) is not None


@pytest.mark.parametrize("kommando", KOMMANDON_UTAN_GH)
def test_kommandon_utan_gh_curl_och_wget_tillats_hur_de_an_ser_ut(kommando: str) -> None:
    assert skal_att_neka(bash(kommando)) is None


# --- Prövningen läser varken disk eller nät --------------------------------------------------


def _forbjudet(*_argument: object, **_namngivna: object) -> None:
    raise AssertionError("prövningen läste disk eller nät")


def test_provningen_laser_varken_disk_eller_nat(monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as sparren:
        sparren.setattr(builtins, "open", _forbjudet)
        sparren.setattr(Path, "open", _forbjudet)
        sparren.setattr(socket, "socket", _forbjudet)
        sparren.setattr(subprocess, "Popen", _forbjudet)
        skalen = [skal_att_neka(bash("gh pr checks 5")), skal_att_neka(bash("gh pr view 5"))]

    assert skalen[0] is None
    assert SKRIPTET in str(skalen[1])


# --- Hooken som helhet: scripts/betrodd_text.py hook -----------------------------------------

# Så länge får hooken hålla på med ett anrop, också ett mycket långt.
TIDSGRANS_SEKUNDER = 10


def kor_hooken(indata: str, rot: Path = ROT) -> subprocess.CompletedProcess[str]:
    """Kör hooken som inställningarna gör, med indata på standard in."""
    return subprocess.run(
        [sys.executable, "-E", "-s", str(rot / SKRIPTET), "hook"],
        input=indata,
        capture_output=True,
        text=True,
        check=False,
        timeout=TIDSGRANS_SEKUNDER,
    )


def test_hooken_tillater_med_kod_0() -> None:
    resultat = kor_hooken(json.dumps(bash("gh pr checks 5")))

    assert resultat.returncode == TILLAT, resultat.stderr


@pytest.mark.parametrize("anrop", [bash("gh pr view 5"), webfetch(f"{SIDAN}/issues/5")])
def test_hooken_nekar_med_kod_2_och_skalet_pa_standard_fel(anrop: dict[str, Any]) -> None:
    resultat = kor_hooken(json.dumps(anrop))

    assert resultat.returncode == NEKA
    assert str(skal_att_neka(anrop)) in resultat.stderr


@pytest.mark.parametrize("indata", ["", "{", "gh pr checks 5", "[]", "null", "5", '"text"'])
def test_hooken_nekar_ett_anrop_som_inte_gar_att_lasa(indata: str) -> None:
    resultat = kor_hooken(indata)

    assert resultat.returncode == NEKA
    assert resultat.stderr.strip()


@pytest.fixture
def rot_med_trasig_provning(tmp_path: Path) -> Path:
    """En kopia av skripten där själva prövningen kastar ett undantag."""
    shutil.copytree(ROT / "scripts", tmp_path / "scripts")
    shutil.copytree(ROT / "config", tmp_path / "config")
    (tmp_path / "scripts" / "betrodd_hook.py").write_text(
        "def skal_att_neka(anrop):\n    raise KeyError('trasig')\n", encoding="utf-8"
    )
    return tmp_path


def test_hooken_nekar_nar_provningen_kraschar(rot_med_trasig_provning: Path) -> None:
    resultat = kor_hooken(json.dumps(bash("gh pr checks 5")), rot_med_trasig_provning)

    assert resultat.returncode == NEKA, resultat.stderr
    assert resultat.stderr.strip()


# --- Mycket långa kommandon ------------------------------------------------------------------

MANGA = 20_000

LANGA_KOMMANDON_SOM_NEKAS = [
    pytest.param("echo a; " * MANGA + "gh pr view 5", id="kedja"),
    pytest.param("A= " * MANGA + "gh pr view 5", id="variabler"),
    pytest.param("gh " + "-R o/r " * MANGA + "pr view 5", id="flaggor-fore-underkommandot"),
    pytest.param(f"gh api {'-H a:b ' * MANGA}{REPOT}/issues/5", id="flaggor-fore-andpunkten"),
    pytest.param("eval " * MANGA + "gh pr view 5", id="eval"),
    pytest.param("echo " + "$(" * MANGA + "gh pr view 5" + ")" * MANGA, id="nastlade"),
    pytest.param('bash -c "' + "gh pr " * MANGA + '"', id="ofullstandiga-gh"),
]

LANGA_KOMMANDON_SOM_TILLATS = [
    pytest.param("gh pr checks 5; " * MANGA, id="kedja"),
    pytest.param("X=$(gh pr view 5 --json number)\n" * MANGA, id="substitutioner"),
    pytest.param(f"gh pr comment 5 --body '{'text ' * MANGA}'", id="lang-text"),
    pytest.param(med_heredoc("en rad text\n" * MANGA), id="lang-heredoc"),
]


@pytest.mark.parametrize("kommando", LANGA_KOMMANDON_SOM_NEKAS)
def test_ett_mycket_langt_kommando_nekas_inom_tidsgransen(kommando: str) -> None:
    resultat = kor_hooken(json.dumps(bash(kommando)))

    assert resultat.returncode == NEKA


@pytest.mark.parametrize("kommando", LANGA_KOMMANDON_SOM_TILLATS)
def test_ett_mycket_langt_kommando_tillats_inom_tidsgransen(kommando: str) -> None:
    resultat = kor_hooken(json.dumps(bash(kommando)))

    assert resultat.returncode == TILLAT, resultat.stderr[-500:]


# --- Punkt 6: kända rester -------------------------------------------------------------------
# Hooken är ett skyddsräcke mot misstag, inte en gräns. De här anropen kan ge andras text och
# tillåts ändå. Provet visar att resterna är medvetna. Blir någon av dem nekad ska R9 ändras.

KANDA_RESTER = [
    pytest.param(bash("gh pr diff 5"), id="diffen-i-en-pr"),
    pytest.param(bash("gh run view 123456 --log"), id="loggar-fran-ci"),
    pytest.param(
        bash(f"gh api -X PATCH {REPOT}/issues/5 -f state=open --jq .body"),
        id="jq-valjer-texten-ur-svaret-pa-en-skrivning",
    ),
    pytest.param(
        {"tool_name": "mcp__github__get_issue", "tool_input": {"issue_number": 5}},
        id="mcp-server",
    ),
    pytest.param(
        {"tool_name": "mcp__browser__navigate", "tool_input": {"url": f"{SIDAN}/issues/5"}},
        id="webblasare",
    ),
    pytest.param(
        bash("gh pr view --json number $(cat n) --json title"),
        id="flaggor-efter-en-substitution",
    ),
    pytest.param(bash("G=g; ${G}h issue view 5"), id="gh-som-byggs-ihop"),
    pytest.param(bash("bash las_issue.sh 5"), id="kommando-i-ett-skript"),
]


@pytest.mark.parametrize("anrop", KANDA_RESTER)
def test_kanda_rester_tillats(anrop: dict[str, Any]) -> None:
    assert skal_att_neka(anrop) is None
