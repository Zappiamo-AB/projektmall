"""Inkopplingen av hooken för betrodd text i `.claude/settings.json` (beslut R9 punkt 5).

Proven kör det riktiga kommandot ur filen med `sh`, som Claude Code gör, i ett tillfälligt
projekt. Arbetskatalogen är en annan än projektet, så att kommandot måste använda
`CLAUDE_PROJECT_DIR`. `GITHUB_ACTIONS` rensas ur miljön, eftersom proven också körs i CI.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROT = Path(__file__).resolve().parents[2]
INSTALLNINGARNA = ROT / ".claude" / "settings.json"
SKRIPTET = "scripts/betrodd_text.py"
TILLAT = 0
NEKA = 2
TIDSGRANS_SEKUNDER = 30

VANLIGT = {"tool_name": "Bash", "tool_input": {"command": "git status"}}
LASNINGAR = [
    pytest.param(
        {"tool_name": "Bash", "tool_input": {"command": "gh issue view 5"}},
        id="Bash",
    ),
    pytest.param(
        {
            "tool_name": "WebFetch",
            "tool_input": {"url": "https://github.com/o/r/issues/5", "prompt": "Sammanfatta."},
        },
        id="WebFetch",
    ),
]

# Skriptet lämnar ett spår bredvid sig och nekar.
LAMNAR_SPAR = """
import pathlib, sys
pathlib.Path(__file__).with_name("spar.txt").write_text("kördes")
sys.exit(2)
"""
KRASCHER = [
    pytest.param("raise KeyError('trasig')\n", id="undantag"),
    pytest.param("def (\n", id="syntaxfel"),
    pytest.param("import os, signal\nos.kill(os.getpid(), signal.SIGKILL)\n", id="python-dodas"),
]


def _omfattar(matcher: str, verktyg: str) -> bool:
    """Tom text och `*` gäller alla verktyg. Annars är matchern ett mönster för hela namnet."""
    return matcher in {"", "*"} or re.fullmatch(matcher, verktyg) is not None


def _hookarna(verktyg: str) -> list[dict[str, Any]]:
    """Hookarna i `PreToolUse` som körs för verktyget."""
    grupper = json.loads(INSTALLNINGARNA.read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    return [
        hook
        for grupp in grupper
        if _omfattar(grupp.get("matcher", ""), verktyg)
        for hook in grupp["hooks"]
    ]


def _kommandot(verktyg: str) -> str:
    """Kommandot som kör skriptet för betrodd text före verktyget."""
    (hook,) = [hook for hook in _hookarna(verktyg) if SKRIPTET in hook.get("command", "")]
    assert hook["type"] == "command"
    return str(hook["command"])


def _miljon(projekt: Path, tillagg: dict[str, str]) -> dict[str, str]:
    egen = {namn: varde for namn, varde in os.environ.items() if namn != "GITHUB_ACTIONS"}
    return {**egen, "CLAUDE_PROJECT_DIR": str(projekt), **tillagg}


def _kor(anrop: dict[str, Any], projekt: Path, **tillagg: str) -> subprocess.CompletedProcess[str]:
    """Kör kommandot ur inställningarna med anropet på standard in."""
    return subprocess.run(
        ["sh", "-c", _kommandot(anrop["tool_name"])],
        input=json.dumps(anrop),
        env=_miljon(projekt, tillagg),
        cwd=projekt.parent,
        capture_output=True,
        text=True,
        check=False,
        timeout=TIDSGRANS_SEKUNDER,
    )


@pytest.fixture(params=["projekt", "projekt med mellanslag"])
def projekt(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    """Ett projekt med repots skript och listor."""
    rot = tmp_path / request.param
    for katalog in ("scripts", "config"):
        utan_cache = shutil.ignore_patterns("__pycache__")
        shutil.copytree(ROT / katalog, rot / katalog, ignore=utan_cache)
    return rot


def _byt_skriptet(projekt: Path, innehall: str) -> None:
    (projekt / SKRIPTET).write_text(innehall, encoding="utf-8")


@pytest.mark.parametrize("verktyg", ["Bash", "WebFetch"])
def test_hooken_ar_inkopplad_fore_verktyget(verktyg: str) -> None:
    assert SKRIPTET in _kommandot(verktyg)


@pytest.mark.parametrize("anrop", LASNINGAR)
def test_en_lasning_av_andras_text_nekas_med_skalet(anrop: dict[str, Any], projekt: Path) -> None:
    resultat = _kor(anrop, projekt)

    assert resultat.returncode == NEKA
    assert SKRIPTET in resultat.stderr
    assert "Traceback" not in resultat.stderr


def test_ett_vanligt_kommando_tillats(projekt: Path) -> None:
    resultat = _kor(VANLIGT, projekt)

    assert resultat.returncode == TILLAT, resultat.stderr


def test_anropet_nekas_nar_skriptet_saknas(projekt: Path) -> None:
    (projekt / SKRIPTET).unlink()

    assert _kor(VANLIGT, projekt).returncode == NEKA


@pytest.mark.parametrize("innehall", KRASCHER)
def test_anropet_nekas_nar_python_kraschar(innehall: str, projekt: Path) -> None:
    _byt_skriptet(projekt, innehall)

    assert _kor(VANLIGT, projekt).returncode == NEKA


def test_i_ci_tillats_anropet_utan_att_skriptet_kors(projekt: Path) -> None:
    """I CI är arbetskatalogen PR:ens utcheckning, så hooken skulle köra PR:ens kod."""
    _byt_skriptet(projekt, LAMNAR_SPAR)
    sparet = (projekt / SKRIPTET).with_name("spar.txt")

    assert _kor(VANLIGT, projekt, GITHUB_ACTIONS="true").returncode == TILLAT
    assert not sparet.exists()

    # Utan variabeln körs samma skript, så att provet ovan inte är grönt av ett annat skäl.
    assert _kor(VANLIGT, projekt).returncode == NEKA
    assert sparet.exists()
