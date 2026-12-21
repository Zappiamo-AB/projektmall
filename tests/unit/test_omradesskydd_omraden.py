"""Testfilernas område läses från `.claude/omraden.json`, så att rollerna fungerar i alla språk.

Inställningen har nyckeln `tester` med en lista över mönster för testfilerna, räknade från
roten i filens worktree. `*` matchar inom ett led, `**` över flera led. Testskrivaren skriver
bara i testfilerna, och implementeraren skriver aldrig i dem. Saknas inställningen gäller
`tests/**`. Går den inte att läsa nekas båda rollerna, eftersom skyddet nekar när det inte kan
avgöra. De styrande dokumenten och `.git` är stängda för båda, vad mönstren än säger.
"""

import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import omradesskydd as skript

TILLAT = 0
NEKA = 2
TESTSKRIVARE = "testskrivare"
IMPLEMENTERARE = "implementerare"
MALLENS_ROT = Path(__file__).resolve().parents[2]

GO = ["**/*_test.go"]
RUST = ["tests/**", "src/**/tests.rs"]


def projekt_med_omraden(tmp_path: Path, innehall: str | None) -> Path:
    """En projektkatalog med `.claude/omraden.json`, eller utan den om innehållet är None."""
    projekt = tmp_path / "projekt"
    (projekt / ".claude").mkdir(parents=True)
    if innehall is not None:
        (projekt / ".claude" / "omraden.json").write_text(innehall, encoding="utf-8")
    return projekt


def projekt_med_tester(tmp_path: Path, monster: list[str]) -> Path:
    return projekt_med_omraden(tmp_path, json.dumps({"tester": monster}))


def skriv(monkeypatch: pytest.MonkeyPatch, roll: str, projekt: Path, fil: str) -> int:
    """Kör hooken för ett Write av filen, relativt projektkatalogen."""
    anrop = {"tool_name": "Write", "tool_input": {"file_path": str(projekt / fil)}}
    monkeypatch.setattr(sys, "argv", ["omradesskydd.py", roll])
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(projekt))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(anrop)))
    return skript.main()


@pytest.mark.parametrize(
    "fil", ["internal/pris/regler_test.go", "regler_test.go", "cmd/sorterare/main_test.go"]
)
def test_testskrivaren_far_skriva_go_tester_bredvid_koden(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fil: str
) -> None:
    projekt = projekt_med_tester(tmp_path, GO)
    assert skriv(monkeypatch, TESTSKRIVARE, projekt, fil) == TILLAT


@pytest.mark.parametrize("fil", ["internal/pris/regler.go", "go.mod", "tests/regler_test.py"])
def test_testskrivaren_far_inte_skriva_annat_an_go_tester(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fil: str
) -> None:
    projekt = projekt_med_tester(tmp_path, GO)
    assert skriv(monkeypatch, TESTSKRIVARE, projekt, fil) == NEKA


@pytest.mark.parametrize("fil", ["internal/pris/regler_test.go", "internal/pris/Regler_TEST.go"])
def test_implementeraren_far_inte_skriva_go_tester(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fil: str
) -> None:
    projekt = projekt_med_tester(tmp_path, GO)
    assert skriv(monkeypatch, IMPLEMENTERARE, projekt, fil) == NEKA


@pytest.mark.parametrize("fil", ["internal/pris/regler.go", "tests/hjalp.go", "go.mod"])
def test_implementeraren_far_skriva_go_kod(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fil: str
) -> None:
    projekt = projekt_med_tester(tmp_path, GO)
    assert skriv(monkeypatch, IMPLEMENTERARE, projekt, fil) == TILLAT


@pytest.mark.parametrize("fil", ["tests/flytt.rs", "src/pris/tests.rs", "src/a/b/tests.rs"])
def test_rust_tester_hor_till_testskrivaren(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fil: str
) -> None:
    projekt = projekt_med_tester(tmp_path, RUST)
    assert skriv(monkeypatch, TESTSKRIVARE, projekt, fil) == TILLAT
    assert skriv(monkeypatch, IMPLEMENTERARE, projekt, fil) == NEKA


@pytest.mark.parametrize("fil", ["src/pris/mod.rs", "src/lib.rs", "Cargo.toml"])
def test_rust_kod_hor_till_implementeraren(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fil: str
) -> None:
    projekt = projekt_med_tester(tmp_path, RUST)
    assert skriv(monkeypatch, IMPLEMENTERARE, projekt, fil) == TILLAT
    assert skriv(monkeypatch, TESTSKRIVARE, projekt, fil) == NEKA


def test_en_stjarna_matchar_bara_inom_ett_led(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    projekt = projekt_med_tester(tmp_path, ["tests/*.rs"])
    assert skriv(monkeypatch, TESTSKRIVARE, projekt, "tests/flytt.rs") == TILLAT
    assert skriv(monkeypatch, TESTSKRIVARE, projekt, "tests/a/flytt.rs") == NEKA


@pytest.mark.parametrize(
    "fil", ["CLAUDE.md", "specs/001/spec.md", ".claude/omraden.json", ".git/config"]
)
@pytest.mark.parametrize("roll", [TESTSKRIVARE, IMPLEMENTERARE])
def test_styrande_dokument_och_git_ar_stangda_vad_monstren_an_sager(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, roll: str, fil: str
) -> None:
    projekt = projekt_med_tester(tmp_path, ["**"])
    assert skriv(monkeypatch, roll, projekt, fil) == NEKA


def test_utan_installning_galler_tests(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    projekt = projekt_med_omraden(tmp_path, None)
    assert skriv(monkeypatch, TESTSKRIVARE, projekt, "tests/unit/test_x.py") == TILLAT
    assert skriv(monkeypatch, TESTSKRIVARE, projekt, "internal/x_test.go") == NEKA
    assert skriv(monkeypatch, IMPLEMENTERARE, projekt, "internal/x_test.go") == TILLAT


@pytest.mark.parametrize(
    "innehall",
    [
        "inte json",
        "[]",
        '{"annat": ["tests/**"]}',
        '{"tester": "tests/**"}',
        '{"tester": []}',
        '{"tester": ["tests/**", 3]}',
    ],
)
@pytest.mark.parametrize("roll", [TESTSKRIVARE, IMPLEMENTERARE])
def test_en_trasig_installning_nekar_bada_rollerna(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, roll: str, innehall: str
) -> None:
    projekt = projekt_med_omraden(tmp_path, innehall)
    assert skriv(monkeypatch, roll, projekt, "tests/unit/test_x.py") == NEKA


def test_nekandet_namnger_den_trasiga_installningen(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    projekt = projekt_med_omraden(tmp_path, "inte json")
    skriv(monkeypatch, TESTSKRIVARE, projekt, "tests/unit/test_x.py")
    assert "omraden.json" in capsys.readouterr().err


def test_mallens_installning_ger_tests_till_testskrivaren() -> None:
    installning = json.loads((MALLENS_ROT / ".claude" / "omraden.json").read_text("utf-8"))
    assert installning == {"tester": ["tests/**"]}


def test_ett_fragetecken_matchar_ett_tecken_inom_ett_led(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    projekt = projekt_med_tester(tmp_path, ["tests/?.rs"])
    assert skriv(monkeypatch, TESTSKRIVARE, projekt, "tests/a.rs") == TILLAT
    assert skriv(monkeypatch, TESTSKRIVARE, projekt, "tests/ab.rs") == NEKA


def test_en_punkt_i_monstret_ar_bara_en_punkt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    projekt = projekt_med_tester(tmp_path, RUST)
    assert skriv(monkeypatch, TESTSKRIVARE, projekt, "src/a/testsXrs") == NEKA


@pytest.mark.parametrize("roll", [TESTSKRIVARE, IMPLEMENTERARE])
def test_en_installning_som_ar_en_katalog_nekar_bada_rollerna(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, roll: str
) -> None:
    projekt = projekt_med_omraden(tmp_path, None)
    (projekt / ".claude" / "omraden.json").mkdir()
    assert skriv(monkeypatch, roll, projekt, "tests/unit/test_x.py") == NEKA
