"""Hooken som håller förgranskaren och utforskaren till att läsa (beslut R3).

Hooken prövas som helhet: anropet kommer som JSON på standard in, projektkatalogen står i
CLAUDE_PROJECT_DIR och svaret är 0 (tillåt) eller 2 (neka, med skälet på standard fel).
`Bash` har en spärrlista: läsande kommandon tillåts, det som ändrar repot, GitHub
eller filer nekas. `Read`, `Grep` och `Glob` får läsa i repot och i sessionens
`tool-results/` och scratchpad, som hooken känner igen ur anropets `session_id` och
`transcript_path`.

Varje worktree som `git worktree list` visar räknas som repot (beslut R3). De testerna
skapar riktiga worktrees i `tmp_path`.
"""

import io
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import subagentskydd as skript

PROJEKT = Path("/repo/projekt")
TILLAT = 0
NEKA = 2

# Sessionen som anropet kommer från, som Claude Code lägger dem: utskriften i
# `~/.claude/projects/<projektmapp>/<session>.jsonl`, stora utdata i
# `<projektmapp>/<session>/tool-results/` och scratchpad i
# `<tmp>/claude-<uid>/<projektmapp>/<session>/scratchpad`.
SESSION = "1a2b3c4d-0000-4000-8000-000000000001"
ANNAN_SESSION = "9f8e7d6c-0000-4000-8000-000000000002"
PROJEKTMAPP = Path("/Users/agaren/.claude/projects/-repo-projekt")
TRANSKRIPT = PROJEKTMAPP / f"{SESSION}.jsonl"
TOOL_RESULTS = PROJEKTMAPP / SESSION / "tool-results"
ANDRA_SESSIONENS_TOOL_RESULTS = PROJEKTMAPP / ANNAN_SESSION / "tool-results"
TMP = Path("/private/tmp/claude-501/-repo-projekt")
SCRATCHPAD = TMP / SESSION / "scratchpad"
ANDRA_SESSIONENS_SCRATCHPAD = TMP / ANNAN_SESSION / "scratchpad"


def i_sessionen(anrop: dict[str, object]) -> dict[str, object]:
    """Anropet med fälten som Claude Code skickar om sessionen."""
    return {
        "session_id": SESSION,
        "transcript_path": str(TRANSKRIPT),
        "cwd": str(PROJEKT),
        "hook_event_name": "PreToolUse",
        **anrop,
    }


def bash(kommando: str) -> dict[str, object]:
    return i_sessionen({"tool_name": "Bash", "tool_input": {"command": kommando}})


def verktyg(namn: str, indata: dict[str, str]) -> dict[str, object]:
    return i_sessionen({"tool_name": namn, "tool_input": indata})


def kor_hooken(monkeypatch: pytest.MonkeyPatch, anrop: object, projekt: Path = PROJEKT) -> int:
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(projekt))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(anrop)))
    return skript.main()


def namnges(namn: str, text: str) -> bool:
    """Sant om namnet står i texten som ett eget ord, inte som en del av ett längre ord."""
    return re.search(rf"(?<![\w-]){re.escape(namn)}(?![\w-])", text) is not None


# --- spec 002 US3 scenario 6: läsande kommandon tillåts, med pipes, citattecken och flaggor ---

LASANDE_KOMMANDON = [
    'grep -n "def \\|avsnittet" scripts/uppgifter.py | head',
    'grep -c -F -e "- [" specs/002-arbetssatt/tasks.md',
    "git grep -n T240 HEAD -- specs/002-arbetssatt/tasks.md",
    "git show HEAD:scripts/uppgifter.py | sed -n '1,40p'",
    "git show origin/main:CLAUDE.md; git log --oneline -5",
    "git log --oneline origin/main..HEAD && git diff --stat origin/main...HEAD",
    "git ls-tree -r --name-only HEAD specs",
    "git fetch origin main",
    "wc -l $(git ls-files scripts)",
    "rg -n 'T240' specs",
    "grep -P 'T24\\d' specs/002-arbetssatt/tasks.md",
    "grep -rnq --color=always TILLATNA scripts",
    "grep -f monster.txt scripts",
    "grep -E 'TILLATNA|NEKA' scripts",
    "grep -rn /api/prisforslag src",
    "grep -rn TILLATNA {scripts,tests}",
    "grep -rn T240 *",
    "grep -rn '[X]' specs",
    'grep -n "a > b" README.md',
    f"cat {TOOL_RESULTS}/b0bv3ssu3.txt | head -50",
    f"tail -n 20 {SCRATCHPAD}/utdata.txt",
    "find specs -name '*.md' | sort | uniq",
    "ls -la specs/002-arbetssatt",
    "jq '.tool_name' tests/unit/anrop.json",
    "gh pr view 107 --json title,body,files",
    "gh pr diff 107 --name-only; gh pr checks 107",
    "gh issue view 103",
    "gh issue list --state open --limit 5",
    "gh project item-list 1 --owner Zappiamo-AB --format json",
    "gh api repos/Zappiamo-AB/projekt/pulls/107/comments",
    "gh api -X GET search/issues -f q='repo:Zappiamo-AB/projekt konflikt'",
    "gh api -X GET search/issues --raw-field q=konflikt",
    "gh pr status",
    "gh search issues konflikt --repo Zappiamo-AB/projekt",
    "gh run list --workflow bocka-av.yml --limit 5",
    "gh run view 123456",
    "gh project field-list 1 --owner Zappiamo-AB --format json",
    'grep -n "git push" CLAUDE.md',
    "grep -rn 'rm -rf' docs",
    "git log --oneline 2>/dev/null | head",
    "gh pr checks 107 2>&1 | tail -5",
    "uv run pytest tests/unit/test_uppgifter.py",
    "make check",
    "python3 scripts/uppgifter.py nasta",
]


@pytest.mark.parametrize("kommando", LASANDE_KOMMANDON)
def test_lasande_kommandon_tillats(monkeypatch: pytest.MonkeyPatch, kommando: str) -> None:
    assert kor_hooken(monkeypatch, bash(kommando)) == TILLAT


# --- spec 002 US3 scenario 7: sessionens tool-results/ och scratchpad går att läsa ---


@pytest.mark.parametrize(
    ("namn", "indata"),
    [
        ("Read", {"file_path": f"{TOOL_RESULTS}/b0bv3ssu3.txt"}),
        ("Read", {"file_path": f"{SCRATCHPAD}/utdata.txt"}),
        ("Grep", {"pattern": "T240", "path": str(TOOL_RESULTS)}),
        ("Grep", {"pattern": "T240", "path": f"{SCRATCHPAD}/utdata.txt"}),
        ("Glob", {"pattern": "*.txt", "path": str(TOOL_RESULTS)}),
        ("Glob", {"pattern": f"{SCRATCHPAD}/**/*.txt"}),
    ],
)
def test_sessionens_tool_results_och_scratchpad_far_lasas(
    monkeypatch: pytest.MonkeyPatch, namn: str, indata: dict[str, str]
) -> None:
    assert kor_hooken(monkeypatch, verktyg(namn, indata)) == TILLAT


@pytest.mark.parametrize(
    ("namn", "indata"),
    [
        ("Read", {"file_path": f"{ANDRA_SESSIONENS_TOOL_RESULTS}/b0bv3ssu3.txt"}),
        ("Read", {"file_path": f"{ANDRA_SESSIONENS_SCRATCHPAD}/utdata.txt"}),
        ("Read", {"file_path": f"{TOOL_RESULTS}/../../../../../.aws/credentials"}),
        ("Read", {"file_path": f"{SCRATCHPAD}/../../../../hemligt.txt"}),
        ("Grep", {"pattern": "token", "path": str(ANDRA_SESSIONENS_TOOL_RESULTS)}),
        ("Glob", {"pattern": f"{ANDRA_SESSIONENS_SCRATCHPAD}/**/*"}),
    ],
)
def test_andra_sessioners_tool_results_och_scratchpad_far_inte_lasas(
    monkeypatch: pytest.MonkeyPatch, namn: str, indata: dict[str, str]
) -> None:
    assert kor_hooken(monkeypatch, verktyg(namn, indata)) == NEKA


def test_tool_results_far_inte_lasas_nar_anropet_saknar_sessionen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Utan `session_id` och `transcript_path` kan hooken inte avgöra vems utdata det är."""
    anrop = {"tool_name": "Read", "tool_input": {"file_path": f"{TOOL_RESULTS}/b0bv3ssu3.txt"}}
    assert kor_hooken(monkeypatch, anrop) == NEKA


@pytest.mark.parametrize(
    ("namn", "indata"),
    [
        ("Read", {"file_path": "/repo/projekt/CLAUDE.md"}),
        ("Read", {"file_path": "specs/001-webbplats-pris-bokning/spec.md"}),
        ("Grep", {"pattern": "/etc/passwd", "path": "src"}),
        ("Grep", {"pattern": "radtext"}),
        ("Glob", {"pattern": "src/**/*.py"}),
        ("Glob", {"pattern": "**/*.md", "path": "/repo/projekt/docs"}),
    ],
)
def test_lasning_inne_i_repot_tillats(
    monkeypatch: pytest.MonkeyPatch, namn: str, indata: dict[str, str]
) -> None:
    assert kor_hooken(monkeypatch, verktyg(namn, indata)) == TILLAT


@pytest.mark.parametrize(
    ("namn", "indata"),
    [
        ("Read", {"file_path": "/Users/agaren/.aws/credentials"}),
        ("Read", {"file_path": "~/.ssh/id_ed25519"}),
        ("Read", {"file_path": "../annat-repo/.env"}),
        ("Read", {"file_path": "/repo/projekt-kopia/hemligt.txt"}),
        ("Grep", {"pattern": "token", "path": "/Users/agaren/.claude"}),
        ("Glob", {"pattern": "/Users/agaren/**/*.pem"}),
        ("Glob", {"pattern": "../../**/*", "path": "src"}),
    ],
)
def test_lasning_utanfor_repot_och_sessionen_nekas(
    monkeypatch: pytest.MonkeyPatch, namn: str, indata: dict[str, str]
) -> None:
    assert kor_hooken(monkeypatch, verktyg(namn, indata)) == NEKA


# --- repots alla worktrees (beslut R3) ---


@dataclass(frozen=True)
class Worktrees:
    """Ett git-repo i `huvud` och en worktree till i `annan`, bredvid varandra."""

    huvud: Path
    annan: Path


def kor_git(katalog: Path, *argument: str) -> None:
    """Kör git i katalogen utan användarens egen git-konfiguration."""
    miljo = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    subprocess.run(["git", *argument], cwd=katalog, env=miljo, check=True, capture_output=True)


def skapa_repo(huvud: Path) -> None:
    """Ett git-repo med en första commit, så att det går att lägga till en worktree."""
    huvud.mkdir(parents=True)
    kor_git(huvud, "init", "-q")
    kor_git(huvud, "commit", "-q", "--allow-empty", "-m", "start")


@pytest.fixture
def worktrees(tmp_path: Path) -> Worktrees:
    huvud = tmp_path / "huvud"
    annan = tmp_path / "annan"
    skapa_repo(huvud)
    kor_git(huvud, "worktree", "add", "-q", "-b", "annan", str(annan))
    return Worktrees(huvud=huvud, annan=annan)


def med_katalogerna(indata: dict[str, str], worktrees: Worktrees) -> dict[str, str]:
    """Indata med `{huvud}`, `{annan}` och `{tmp}` utbytta mot katalogerna i testet."""
    kataloger = {
        "huvud": worktrees.huvud,
        "annan": worktrees.annan,
        "tmp": worktrees.huvud.parent,
    }
    return {falt: varde.format(**kataloger) for falt, varde in indata.items()}


LASNING_I_DEN_ANDRA_WORKTREEN = [
    ("Read", {"file_path": "{annan}/CLAUDE.md"}),
    ("Read", {"file_path": "{annan}/specs/002-arbetssatt/tasks.md"}),
    ("Read", {"file_path": "../annan/CLAUDE.md"}),
    ("Grep", {"pattern": "T246", "path": "{annan}/specs"}),
    ("Grep", {"pattern": "T246", "path": "{annan}"}),
    ("Grep", {"pattern": "T246", "path": "../annan/scripts"}),
    ("Glob", {"pattern": "**/*.py", "path": "{annan}/scripts"}),
    ("Glob", {"pattern": "{annan}/tests/**/*.py"}),
    ("Glob", {"pattern": "../annan/**/*.md"}),
]


@pytest.mark.parametrize(("namn", "indata"), LASNING_I_DEN_ANDRA_WORKTREEN)
def test_lasning_i_en_annan_worktree_tillats(
    monkeypatch: pytest.MonkeyPatch, worktrees: Worktrees, namn: str, indata: dict[str, str]
) -> None:
    anrop = verktyg(namn, med_katalogerna(indata, worktrees))
    assert kor_hooken(monkeypatch, anrop, worktrees.huvud) == TILLAT


@pytest.mark.parametrize(
    ("namn", "indata"),
    [
        ("Read", {"file_path": "{huvud}/CLAUDE.md"}),
        ("Grep", {"pattern": "T246", "path": "{huvud}/specs"}),
        ("Glob", {"pattern": "{huvud}/**/*.md"}),
    ],
)
def test_lasning_i_huvudworktreen_fran_en_annan_worktree_tillats(
    monkeypatch: pytest.MonkeyPatch, worktrees: Worktrees, namn: str, indata: dict[str, str]
) -> None:
    anrop = verktyg(namn, med_katalogerna(indata, worktrees))
    assert kor_hooken(monkeypatch, anrop, worktrees.annan) == TILLAT


def test_lasning_i_huvudworktreen_fran_en_worktree_som_ligger_i_den_tillats(
    monkeypatch: pytest.MonkeyPatch, worktrees: Worktrees
) -> None:
    """Projektkatalogen är den inre worktreen, och filen ligger i den yttre."""
    inre = worktrees.huvud / ".claude" / "worktrees" / "inre"
    kor_git(worktrees.huvud, "worktree", "add", "-q", "-b", "inre", str(inre))
    anrop = verktyg("Read", {"file_path": str(worktrees.huvud / "CLAUDE.md")})
    assert kor_hooken(monkeypatch, anrop, inre) == TILLAT


LASNING_UTANFOR_ALLA_WORKTREES = [
    ("Read", {"file_path": "{tmp}/utanfor/hemligt.txt"}),
    ("Read", {"file_path": "{annan}-kopia/hemligt.txt"}),
    ("Read", {"file_path": "{annan}/../utanfor/hemligt.txt"}),
    ("Read", {"file_path": "../utanfor/hemligt.txt"}),
    ("Grep", {"pattern": "token", "path": "{tmp}"}),
    ("Grep", {"pattern": "token", "path": "../utanfor"}),
    ("Glob", {"pattern": "{tmp}/**/*"}),
    ("Glob", {"pattern": "../../**/*", "path": "{annan}/src"}),
    ("Glob", {"pattern": "**/*.pem", "path": "{tmp}/utanfor"}),
]


@pytest.mark.parametrize(("namn", "indata"), LASNING_UTANFOR_ALLA_WORKTREES)
def test_lasning_utanfor_alla_worktrees_nekas(
    monkeypatch: pytest.MonkeyPatch, worktrees: Worktrees, namn: str, indata: dict[str, str]
) -> None:
    anrop = verktyg(namn, med_katalogerna(indata, worktrees))
    assert kor_hooken(monkeypatch, anrop, worktrees.huvud) == NEKA


def test_en_annan_worktree_nas_inte_ut_ur_genom_en_symbolisk_lank(
    monkeypatch: pytest.MonkeyPatch, worktrees: Worktrees
) -> None:
    utanfor = worktrees.huvud.parent / "utanfor"
    utanfor.mkdir()
    (worktrees.annan / "lank").symlink_to(utanfor)
    anrop = verktyg("Read", {"file_path": str(worktrees.annan / "lank" / "hemligt.txt")})
    assert kor_hooken(monkeypatch, anrop, worktrees.huvud) == NEKA


@pytest.mark.parametrize(
    ("namn", "indata"),
    [
        ("Read", {"file_path": f"{TOOL_RESULTS}/b0bv3ssu3.txt"}),
        ("Read", {"file_path": f"{SCRATCHPAD}/utdata.txt"}),
        ("Grep", {"pattern": "T246", "path": str(TOOL_RESULTS)}),
        ("Glob", {"pattern": f"{SCRATCHPAD}/**/*.txt"}),
    ],
)
def test_sessionens_tool_results_och_scratchpad_far_lasas_nar_repot_har_flera_worktrees(
    monkeypatch: pytest.MonkeyPatch, worktrees: Worktrees, namn: str, indata: dict[str, str]
) -> None:
    assert kor_hooken(monkeypatch, verktyg(namn, indata), worktrees.huvud) == TILLAT


@pytest.mark.parametrize(
    ("namn", "indata"),
    [
        ("Read", {"file_path": f"{ANDRA_SESSIONENS_TOOL_RESULTS}/b0bv3ssu3.txt"}),
        ("Read", {"file_path": f"{ANDRA_SESSIONENS_SCRATCHPAD}/utdata.txt"}),
        ("Grep", {"pattern": "token", "path": str(ANDRA_SESSIONENS_TOOL_RESULTS)}),
    ],
)
def test_andra_sessioners_mappar_nekas_nar_repot_har_flera_worktrees(
    monkeypatch: pytest.MonkeyPatch, worktrees: Worktrees, namn: str, indata: dict[str, str]
) -> None:
    assert kor_hooken(monkeypatch, verktyg(namn, indata), worktrees.huvud) == NEKA


@pytest.fixture
def projekt_utan_git(tmp_path: Path) -> Path:
    projekt = tmp_path / "projekt"
    projekt.mkdir()
    return projekt


@pytest.mark.parametrize(
    ("namn", "indata"),
    [
        ("Read", {"file_path": "CLAUDE.md"}),
        ("Grep", {"pattern": "T246", "path": "specs"}),
        ("Glob", {"pattern": "**/*.md"}),
    ],
)
def test_en_projektkatalog_utan_git_far_lasas(
    monkeypatch: pytest.MonkeyPatch, projekt_utan_git: Path, namn: str, indata: dict[str, str]
) -> None:
    assert kor_hooken(monkeypatch, verktyg(namn, indata), projekt_utan_git) == TILLAT


@pytest.mark.parametrize(
    ("namn", "indata"),
    [
        ("Read", {"file_path": "../granne/CLAUDE.md"}),
        ("Grep", {"pattern": "T246", "path": "../granne"}),
        ("Glob", {"pattern": "../granne/**/*.md"}),
    ],
)
def test_en_projektkatalog_utan_git_galler_bara_sig_sjalv(
    monkeypatch: pytest.MonkeyPatch, projekt_utan_git: Path, namn: str, indata: dict[str, str]
) -> None:
    (projekt_utan_git.parent / "granne").mkdir()
    assert kor_hooken(monkeypatch, verktyg(namn, indata), projekt_utan_git) == NEKA


def utan_git_i_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """PATH pekar på en tom katalog, så att hooken inte kan köra git."""
    tom = tmp_path / "utan-git"
    tom.mkdir()
    monkeypatch.setenv("PATH", str(tom))


def test_bara_projektkatalogen_galler_nar_git_inte_gar_att_kora(
    monkeypatch: pytest.MonkeyPatch, worktrees: Worktrees, tmp_path: Path
) -> None:
    utan_git_i_path(monkeypatch, tmp_path)
    anrop = verktyg("Read", {"file_path": str(worktrees.annan / "CLAUDE.md")})
    assert kor_hooken(monkeypatch, anrop, worktrees.huvud) == NEKA


def test_projektkatalogen_far_lasas_nar_git_inte_gar_att_kora(
    monkeypatch: pytest.MonkeyPatch, worktrees: Worktrees, tmp_path: Path
) -> None:
    utan_git_i_path(monkeypatch, tmp_path)
    anrop = verktyg("Read", {"file_path": str(worktrees.huvud / "CLAUDE.md")})
    assert kor_hooken(monkeypatch, anrop, worktrees.huvud) == TILLAT


# --- spec 002 US3 scenario 8: spärrlistan nekas, med ett skäl som namnger kommandot ---

SPARRLISTAN = [
    ("git commit -m fel", "git commit"),
    ("git push origin HEAD", "git push"),
    ("git -C ../annat-repo push", "git push"),
    ("git merge origin/main", "git merge"),
    ("git rebase origin/main", "git rebase"),
    ("git reset --hard HEAD~1", "git reset"),
    ("git checkout main", "git checkout"),
    ("git switch -c ny-gren", "git switch"),
    ("git stash", "git stash"),
    ("git tag v1.0", "git tag"),
    ("git fetch origin main:main", "git fetch"),
    ("git fetch origin pull/107/head:pr-107", "git fetch"),
    ("git fetch --upload-pack=touch origin", "--upload-pack"),
    ("git ls-remote --upload-pack='touch x' origin", "--upload-pack"),
    ("gh pr merge 107 --squash", "gh pr merge"),
    ("gh pr close 107", "gh pr close"),
    ("gh pr ready 107", "gh pr ready"),
    ("gh pr edit 107 --add-label granska-igen", "gh pr edit"),
    ("gh pr comment 107 --body hej", "gh pr comment"),
    ("gh pr review 107 --approve", "gh pr review"),
    ("gh api -X POST repos/Zappiamo-AB/projekt/issues", "gh api"),
    ("gh api --method PATCH repos/Zappiamo-AB/projekt/issues/103", "gh api"),
    ("gh api repos/Zappiamo-AB/projekt/issues -f title=fynd", "gh api"),
    ("gh api graphql -F nummer=103 -f query=x", "gh api"),
    ("gh issue close 103", "gh issue close"),
    ("gh issue edit 103 --add-label konflikt", "gh issue edit"),
    ("gh issue comment 103 --body hej", "gh issue comment"),
    ("rm -rf src", "rm"),
    ("mv README.md LASMIG.md", "mv"),
    ("cp README.md kopia.md", "cp"),
    ("gh pr diff 107 > diff.txt", ">"),
    ("git log --oneline >> logg.txt", ">"),
    ("sed -i '' 's/a/b/' CLAUDE.md", "sed -i"),
    ("sed -i.bak 's/a/b/' CLAUDE.md", "sed -i"),
    ("find . -name '*.pyc' -exec rm {} +", "-exec"),
    ("find . -name '*.pyc' -delete", "-delete"),
    ("grep -r --filter='*:gh pr merge 90 --squash' T222 specs", "--filter"),
    ("grep -r '--filter=sh' T222 specs", "--filter"),
    ("grep --save-config=.ugrep T222 specs", "--save-config"),
    ("rg --pre sh T240 specs", "--pre"),
    ("rg --pre=sh T240 specs", "--pre"),
    ("git diff --output=diff.txt origin/main...HEAD", "--output"),
    ("sed --in-place 's/a/b/' CLAUDE.md", "--in-place"),
    ("find . -name '*.pyc' -execdir rm {} +", "-execdir"),
    ("find . -name '*.pyc' -ok rm {} \\;", "-ok"),
    ("gh pr create --draft --title x --body y", "gh pr create"),
    ("gh issue delete 103", "gh issue delete"),
    ("gh project item-delete 1 --id PVTI_x", "gh project item-delete"),
    ("gh run rerun 123456", "gh run rerun"),
    ("gh api repos/Zappiamo-AB/projekt/issues --field title=fynd", "gh api"),
    ("gh api repos/Zappiamo-AB/projekt/issues --raw-field title=fynd", "gh api"),
]

I_EN_KEDJA_ELLER_PIPE = [
    ("gh pr view 107; git push", "git push"),
    ("git log --oneline -5 && rm -rf src", "rm"),
    ("git status || git commit -am fel", "git commit"),
    ("gh pr diff 107 | tee diff.txt", "tee"),
    ("cat CLAUDE.md | sed -i 's/a/b/' CLAUDE.md", "sed -i"),
    ("grep -rn T240 specs | head\ngit push", "git push"),
    ("gh pr view $(gh pr merge 107)", "gh pr merge"),
    ("gh pr view `git push`", "git push"),
    ('grep -rn "$(git push)" specs', "git push"),
]


def nekas_med_namnet(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], kommando: str
) -> str:
    """Kör hooken, kontrollera att den nekar och ge skälet på standard fel."""
    assert kor_hooken(monkeypatch, bash(kommando)) == NEKA
    return capsys.readouterr().err


@pytest.mark.parametrize(("kommando", "namn"), SPARRLISTAN + I_EN_KEDJA_ELLER_PIPE)
def test_kommandon_pa_sparrlistan_nekas_och_namnges(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kommando: str,
    namn: str,
) -> None:
    assert namnges(namn, nekas_med_namnet(monkeypatch, capsys, kommando))


@pytest.mark.parametrize(
    "kommando",
    [
        "gh issue create --title 'Fynd' --body 'Från PR 107'",
        "gh project item-edit --id PVTI_x --project-id PVT_y --field-id F --text Review",
    ],
)
def test_forgranskaren_och_utforskaren_skapar_inga_issues_och_flyttar_inga_kort(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kommando: str,
) -> None:
    """Det gör efterarbetaren (beslut R3)."""
    namn = " ".join(kommando.split()[:3])
    assert namnges(namn, nekas_med_namnet(monkeypatch, capsys, kommando))


# --- spärrlistan gäller oavsett hur kommandot är skrivet (#79) ---

EFTER_SKALORD = [
    ("for n in 1 2; do gh pr merge $n; done", "gh pr merge"),
    ("for n in 1 2\ndo\n  gh pr merge $n\ndone", "gh pr merge"),
    ("while git push; do :; done", "git push"),
    ("until git push; do sleep 1; done", "git push"),
    ("if git push; then :; fi", "git push"),
    ("if true; then rm -rf src; fi", "rm"),
    ("if false; then :; elif git push; then :; fi", "git push"),
    ("if false; then :; else git push; fi", "git push"),
    ("! git push", "git push"),
    ("{ git push; }", "git push"),
    ("stang() { gh pr close 107; }; stang", "gh pr close"),
    ("function stang { gh pr close 107; }", "gh pr close"),
    ("while true; do if true; then git push; fi; done", "git push"),
    ("for fil in *.md; do sed -i 's/a/b/' $fil; done", "sed -i"),
]

EFTER_OMSLAG = [
    ("git ls-files | xargs rm", "rm"),
    ("git ls-files | xargs -0 -n 1 rm -f", "rm"),
    ("git ls-files | xargs -I {} mv {} {}.bak", "mv"),
    ("git ls-files | xargs sed -i 's/a/b/'", "sed -i"),
    ("echo 107 | xargs gh pr merge", "gh pr merge"),
    ("env git push", "git push"),
    ("env -u FOO BAR=1 git push", "git push"),
    ("/usr/bin/env git push", "git push"),
    ("command gh pr merge 107", "gh pr merge"),
    ("command -p rm -rf src", "rm"),
    ("builtin command git push", "git push"),
    ("exec git push", "git push"),
    ("nohup git push", "git push"),
    ("nice -n 5 git push", "git push"),
    ("sudo -u agaren rm -rf src", "rm"),
    ("time -p git push", "git push"),
    ("timeout 5 git push", "git push"),
    ("timeout -s KILL 5m git push", "git push"),
    ("uv run git push", "git push"),
    ("env gh api -X POST repos/Zappiamo-AB/projekt/issues", "gh api"),
    ("env find . -name '*.pyc' -delete", "-delete"),
    ("sudo env FOO=1 nohup git push", "git push"),
    ("for n in 1; do env FOO=1 timeout 5 gh pr merge $n; done", "gh pr merge"),
    ("git ls-files | xargs -I {} sh -c 'rm {}'", "rm"),
]

I_ETT_ANNAT_SKAL = [
    ("bash -c 'git push'", "git push"),
    ("sh -lc 'gh pr merge 107'", "gh pr merge"),
    ("/bin/zsh -c 'rm -rf src'", "rm"),
    ("bash -o pipefail -c 'git push'", "git push"),
    ("bash -c 'git status && git push'", "git push"),
    ("bash -c 'echo x > fil.txt'", ">"),
    ("bash -c \"sh -c 'git push'\"", "git push"),
    ("env FOO=1 bash -c 'git push'", "git push"),
    ("eval 'git push'", "git push"),
    ("eval rm -rf src", "rm"),
    ("bash <<'SLUT'\ngit push\nSLUT", "git push"),
    ("env FOO=1 sh -s <<'SLUT'\nrm -rf src\nSLUT", "rm"),
]


@pytest.mark.parametrize(
    ("kommando", "namn"),
    [
        *EFTER_SKALORD,
        *EFTER_OMSLAG,
        *I_ETT_ANNAT_SKAL,
        ("cat <<'SLUT'\ntext\nSLUT\ngit push", "git push"),
        ("cat <<SLUT\n$(git push)\nSLUT", "git push"),
        ("cat > fil.md <<'SLUT'\ntext\nSLUT", ">"),
    ],
)
def test_sparrlistan_nekas_och_namnges_efter_skalord_omslag_och_i_ett_annat_skal(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kommando: str,
    namn: str,
) -> None:
    assert namnges(namn, nekas_med_namnet(monkeypatch, capsys, kommando))


@pytest.mark.parametrize(
    "kommando",
    [
        "git ls-files scripts | xargs grep -n T240",
        "git ls-files | xargs -n 1 wc -l",
        "echo 107 | xargs -I {} gh pr view {}",
        'for fil in a b; do sed -n 1,5p "$fil"; done',
        'while read -r n; do gh pr view "$n"; done',
        "if grep -q T240 specs/tasks.md; then echo finns; fi",
        "las() { gh pr view 107; }; las",
        "env FOO=1 make check",
        "time make check",
        "timeout 60 gh pr checks 107",
        "uv run pytest tests/unit -k rm",
        "bash -c 'git log --oneline -5'",
        "eval 'git status'",
        "bash scripts/kor.sh rm",
    ],
)
def test_lasande_kommandon_tillats_efter_skalord_omslag_och_i_ett_annat_skal(
    monkeypatch: pytest.MonkeyPatch, kommando: str
) -> None:
    assert kor_hooken(monkeypatch, bash(kommando)) == TILLAT


@pytest.mark.parametrize(
    "kommando",
    [
        "command -v gh",
        "command -v rm",
        "for namn in rm gh; do command -v $namn; done",
        "echo then git push",
        "env FOO=1 grep -rn 'git push' docs",
        "git ls-files | xargs grep -n rm",
        "bash -c 'grep -n \"git push\" CLAUDE.md'",
        "cat <<'SLUT'\ngit push\nSLUT",
        'cat <<"SLUT"\nrm -rf src\nSLUT',
        "cat <<'SLUT'\nit's `gh pr merge 107` > fil\nSLUT\ngit status",
    ],
)
def test_sparrlistans_namn_tillats_som_argument_och_som_text_i_en_heredoc(
    monkeypatch: pytest.MonkeyPatch, kommando: str
) -> None:
    """En heredoc med citerad avgränsare är text när den inte går till ett skal."""
    assert kor_hooken(monkeypatch, bash(kommando)) == TILLAT


@pytest.mark.parametrize(
    "kommando",
    [
        "[[ $x =~ (rm|mv) ]]",
        "[[ $x =~ ^(rm|mv)$ ]]",
        "[[ $x =~ (rm|mv) ]] && echo ja",
        "if [[ $x =~ (rm|mv) ]]; then echo ja; fi",
        "[[ $x == @(rm|mv) ]]",
    ],
)
def test_sparrlistans_namn_tillats_i_ett_monster_i_dubbla_hakparenteser(
    monkeypatch: pytest.MonkeyPatch, kommando: str
) -> None:
    """Parentesen efter `=~` är ett reguljärt uttryck, inte ett kommando."""
    assert kor_hooken(monkeypatch, bash(kommando)) == TILLAT


@pytest.mark.parametrize(
    "kommando",
    [
        "x=(rm mv)",
        "case $x in a) ls;; rm) ls;; esac",
        "case $x in a|rm) ls;; (mv) ls;; esac",
        "echo $(( (1+2)*3 ))",
        "(( rm > 0 )) && echo ja",
        "rm() { echo x; }",
        "ls # rm -rf src",
        "make check # don't",
        "cat <<'A' <<'B'\ngit push\nA\nrm -rf src\nB",
    ],
)
def test_sparrlistans_namn_tillats_dar_skalet_inte_kor_dem(
    monkeypatch: pytest.MonkeyPatch, kommando: str
) -> None:
    assert kor_hooken(monkeypatch, bash(kommando)) == TILLAT


@pytest.mark.parametrize(
    ("kommando", "namn"),
    [
        ("[[ a =~ (b) ]] && git push", "git push"),
        ("[[ $x =~ (a|b) ]]\nrm -rf src", "rm"),
        ("if [[ a =~ (b) ]]; then git push; fi", "git push"),
        ("[[ -n $(git push) ]]", "git push"),
        ("[[ a =~ ($(git push)) ]]", "git push"),
        ("[[ -s <(git push) ]]", "git push"),
        ("echo [[ && git push", "git push"),
        ("x=(a b); git push", "git push"),
        ("x=($(git push))", "git push"),
        ("case a in a) ls;; b) rm -rf src;; esac", "rm"),
        ("case a in (a) git push;; esac", "git push"),
        ("case a in a) ls;; esac; git push", "git push"),
        ("((i++)); git push", "git push"),
        ("echo $(( $(git push) + 1 ))", "git push"),
        ("rm() { git push; }", "git push"),
        ("cat <<-'SLUT'\n\ttext\n\tSLUT\ngit push", "git push"),
        ("cat <<'A' <<'B'\na\nA\nb\nB\nrm -rf src", "rm"),
        ("caffeinate -t 60 git push", "git push"),
        ("exec -a namn git push", "git push"),
        ("gtimeout 5 git push", "git push"),
        ("nocorrect rm -rf src", "rm"),
        ("noglob rm -rf src", "rm"),
        ("setsid git push", "git push"),
        ("stdbuf -o L git push", "git push"),
        ("env -- git push", "git push"),
        ("git ls-files | xargs -- rm", "rm"),
        ("uv run -- git push", "git push"),
        ("echo a#b; git push", "git push"),
        ("echo ${#x}; git push", "git push"),
        ("echo $#; git push", "git push"),
    ],
)
def test_sparrlistan_nekas_och_namnges_vid_villkor_array_case_aritmetik_och_ovriga_omslag(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kommando: str,
    namn: str,
) -> None:
    assert namnges(namn, nekas_med_namnet(monkeypatch, capsys, kommando))


@pytest.mark.parametrize(
    ("kommando", "namn"),
    [
        ("echo ${rad/ #/}; git push", "git push"),
        ("echo ${x:- #}; gh pr merge 107", "gh pr merge"),
        ("echo ${x:- #}\nrm -rf src", "rm"),
        ("echo ${x:-${y:- #}}; git push", "git push"),
        ("echo ${x:-$(git push)}", "git push"),
        ("echo ${x:- `rm -rf src`}", "rm"),
        ("echo ${x:-'}' #}; git push", "git push"),
        ('echo ${x:-"}" #}; git push', "git push"),
        ("echo ${x:-\\} #}; rm -rf src", "rm"),
        ('echo "${x:- #}"; git push', "git push"),
        ('echo "${x:-$(git push)}"', "git push"),
    ],
)
def test_sparrlistan_nekas_och_namnges_i_och_efter_en_expansion(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kommando: str,
    namn: str,
) -> None:
    """Ett `#` inne i `${…}` är ingen kommentar och döljer inte kommandot efter."""
    assert namnges(namn, nekas_med_namnet(monkeypatch, capsys, kommando))


@pytest.mark.parametrize("kommando", ["echo ${x:-a", "echo ${x:-a; ls"])
def test_en_expansion_som_inte_stangs_nekas(monkeypatch: pytest.MonkeyPatch, kommando: str) -> None:
    assert kor_hooken(monkeypatch, bash(kommando)) == NEKA


@pytest.mark.parametrize(
    "kommando",
    [
        "echo ${x:-rm}",
        "echo ${x:- (rm)}",
        "echo ${x:-a; rm}",
        "echo ${x:-a; rm }",
        'echo "${x:-rm}"',
        "echo ${x/ #/} # rm",
    ],
)
def test_sparrlistans_namn_tillats_i_texten_i_en_expansion(
    monkeypatch: pytest.MonkeyPatch, kommando: str
) -> None:
    assert kor_hooken(monkeypatch, bash(kommando)) == TILLAT


@pytest.mark.parametrize(
    ("kommando", "namn"),
    [
        ("echo $'a\\'b #'; git push", "git push"),
        ("echo (#i)a*; rm -rf src", "rm"),
        ("echo $[ 1 #]; git push", "git push"),
        ("echo $${x; rm -rf src", "rm"),
        ("echo a((b|'))')); git push; echo it\\'s", "git push"),
        ("${ git push; }", "git push"),
        ("${| rm -rf src; }", "rm"),
    ],
)
def test_sparrlistan_nekas_och_namnges_efter_tecken_som_kan_dolja_resten_av_raden(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kommando: str,
    namn: str,
) -> None:
    """Mönster som `(#i)a*` och `a((b|c))` är zsh, och `${ …; }` är nya versioner av bash."""
    assert namnges(namn, nekas_med_namnet(monkeypatch, capsys, kommando))


@pytest.mark.parametrize(
    "kommando",
    [
        "(ls",
        "echo x; (ls; pwd",
        "case a in",
        "case a in a) ls",
        "case a in a) ls;;",
        "echo $[1 + 2",
    ],
)
def test_en_parentes_och_ett_case_som_inte_stangs_nekas(
    monkeypatch: pytest.MonkeyPatch, kommando: str
) -> None:
    assert kor_hooken(monkeypatch, bash(kommando)) == NEKA


@pytest.mark.parametrize(
    "kommando",
    [
        "echo $'it\\'s rm'",
        'echo "${x:-it\'s}"',
        'echo "${x#\'"\'}"',
        "echo $((1 + 2)) # rm",
    ],
)
def test_citattecken_i_ansi_citat_och_expansioner_tillats(
    monkeypatch: pytest.MonkeyPatch, kommando: str
) -> None:
    assert kor_hooken(monkeypatch, bash(kommando)) == TILLAT


@pytest.mark.parametrize(
    ("kommando", "namn"),
    [
        ("command [[ a; rm -rf src; ]]", "rm"),
        ("env [[ a; git push; ]]", "git push"),
        ("FOO=1 [[ a; git push; ]]", "git push"),
        ("command [[ a; rm -rf src; echo ]]", "rm"),
        ("env [[ a; git push; echo ]]", "git push"),
        ("FOO=1 [[ a; git push; echo ]]", "git push"),
        ("! env [[ a; git push; echo ]]", "git push"),
        ("env time [[ a; git push; echo ]]", "git push"),
        ("env case a in x; rm -rf src; (true); \\esac", "rm"),
        ("FOO=1 case a in x; git push; (true); \\esac", "git push"),
        ("function f { case $x in a) git push;; esac; }", "git push"),
    ],
)
def test_sparrlistan_nekas_och_namnges_nar_villkor_och_case_bara_ar_argument(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kommando: str,
    namn: str,
) -> None:
    """Efter ett omslag eller en tilldelning är `[[` och `case` inga reserverade ord."""
    assert namnges(namn, nekas_med_namnet(monkeypatch, capsys, kommando))


@pytest.mark.parametrize(
    "kommando",
    [
        "! [[ $x =~ (rm|mv) ]]",
        "time [[ $x =~ (rm|mv) ]]",
        "if true; then case $x in rm) ls;; esac; fi",
        "function f { case $x in rm) ls;; esac; }",
        "time -p [[ $x =~ (rm|mv) ]]",
    ],
)
def test_sparrlistans_namn_tillats_i_villkor_och_case_efter_ett_skalord(
    monkeypatch: pytest.MonkeyPatch, kommando: str
) -> None:
    assert kor_hooken(monkeypatch, bash(kommando)) == TILLAT


def test_ett_kommando_med_mycket_djup_nastling_nekas() -> None:
    """Hooken får krascha. Hookkommandot i agentdefinitionerna svarar då 2 (`|| exit 2`)."""
    djup = 5000
    anrop = bash("echo " + "$(" * djup + "ls" + ")" * djup)
    svar = subprocess.run(
        ["sh", "-c", '"$0" "$1" || exit 2', sys.executable, skript.__file__],
        input=json.dumps(anrop),
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(PROJEKT)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert svar.returncode == NEKA


@pytest.mark.parametrize(
    "kommando",
    [
        "gh issue edit 13 --title '[001] Fas 2: Uppstart, drift och CI'",
        "gh issue edit 13 -b 'Spec 001'",
        "gh issue edit 14 --parent 13",
        "gh issue edit 13 --add-sub-issue=14",
        "gh issue create --title 'US1: Pris' --body 'Spec 001' --parent 13",
    ],
)
def test_forgranskaren_och_utforskaren_nekas_efterarbetarens_gh_issue_edit_och_parent(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    kommando: str,
) -> None:
    """Flaggorna som efterarbetaren får använda gäller bara efterarbetaren (beslut R3 punkt 6)."""
    namn = " ".join(kommando.split()[:3])
    assert namnges(namn, nekas_med_namnet(monkeypatch, capsys, kommando))


# --- det som hooken inte kan avgöra nekas ---


@pytest.mark.parametrize(
    "kommando", ["   ", 'gh pr view "61', 'grep -rn "TILLATNA scripts', "[[ -n a"]
)
def test_tomt_eller_otolkbart_kommando_nekas(
    monkeypatch: pytest.MonkeyPatch, kommando: str
) -> None:
    assert kor_hooken(monkeypatch, bash(kommando)) == NEKA


def test_hooken_slapper_igenom_verktyget_som_lamnar_svaret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    anrop = verktyg("SubagentHandback", {"message": "Status: granskad"})
    assert kor_hooken(monkeypatch, anrop) == TILLAT


def test_hooken_svarar_2_och_forklarar_nar_den_nekar(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert kor_hooken(monkeypatch, bash("git push")) == NEKA
    assert "Subagenten" in capsys.readouterr().err


@pytest.mark.parametrize(
    "anrop",
    [
        {"tool_name": "Bash", "tool_input": {}},
        {"tool_name": "Bash", "tool_input": "gh pr diff 61"},
        {"tool_name": "Write", "tool_input": {"file_path": "CLAUDE.md"}},
        {"tool_name": "Edit", "tool_input": {"file_path": f"{SCRATCHPAD}/utdata.txt"}},
        {"tool_input": {"command": "gh pr diff 61"}},
        "inte ett anrop",
    ],
)
def test_hooken_nekar_nar_den_inte_kan_avgora(
    monkeypatch: pytest.MonkeyPatch, anrop: object
) -> None:
    assert kor_hooken(monkeypatch, anrop) == NEKA


def test_hooken_nekar_trasig_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("inte json"))
    assert skript.main() == NEKA


def test_hooken_nekar_utan_projektkatalog(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(bash("gh pr diff 61"))))
    assert skript.main() == NEKA
