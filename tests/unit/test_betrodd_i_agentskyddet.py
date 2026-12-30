"""Andras text läses bara med skriptet också i en autonom session (beslut R9 punkt 5 och R6).

`scripts/agentskydd.py` gör samma kontroll som hooken i `.claude/settings.json`, med modulen
`betrodd_hook` som ligger bredvid skriptet i klonen av `main`.
"""

import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import agentskydd as skript
from exempelprojekt import EXEMPEL, byt_skyddet, skapa_worktree
from pythonversionen import fasta_tolken

ROT = Path(__file__).resolve().parents[2]
SKRIPTET = "scripts/betrodd_text.py"
KONTROLLERNA = "gh api repos/o/r/commits/abc/check-runs"
LASER_EN_ISSUE = "gh api repos/o/r/issues/5"


@pytest.fixture(autouse=True)
def exempelprojektets_skydd(monkeypatch: pytest.MonkeyPatch) -> None:
    """Proven gäller exempelprojektet, inte mallens `agent/projekt.json`."""
    byt_skyddet(monkeypatch, EXEMPEL)


@pytest.fixture
def projekt(tmp_path: Path) -> Path:
    """En worktree med tomma överkataloger och inget annat."""
    return skapa_worktree(tmp_path, EXEMPEL)


def _prova(verktyg: str, indata: dict[str, str], projekt: Path, minuter: float = 5) -> str | None:
    slut = minuter >= skript.GRANS_MINUTER
    session = skript.Session(projekt=projekt, katalog=projekt, tiden_ar_slut=slut)
    return skript.skal_att_neka_anrop({"tool_name": verktyg, "tool_input": indata}, session)


def _bash(kommando: str, projekt: Path, minuter: float = 5) -> str | None:
    return _prova("Bash", {"command": kommando}, projekt, minuter)


@pytest.mark.parametrize(
    "kommando",
    [
        LASER_EN_ISSUE,
        f"bash -c '{LASER_EN_ISSUE}'",
        f"git status && {LASER_EN_ISSUE}",
    ],
)
def test_en_lasning_av_andras_text_nekas_med_hanvisning_till_skriptet(
    kommando: str, projekt: Path
) -> None:
    assert SKRIPTET in (_bash(kommando, projekt) or "")


def test_efter_30_minuter_nekas_en_lasning_av_andras_text(projekt: Path) -> None:
    assert SKRIPTET in (_bash(LASER_EN_ISSUE, projekt, minuter=31) or "")


def test_curl_mot_githubs_api_nekas_med_hanvisning_till_skriptet(projekt: Path) -> None:
    skal = _bash("curl -s https://api.github.com/repos/o/r/issues/5", projekt)
    assert SKRIPTET in (skal or "")


@pytest.mark.parametrize(
    "kommando",
    [
        "gh api -X POST repos/o/r/issues/5/comments -f body=x",
        "gh api -X PATCH repos/o/r/pulls/5 -f body=x",
    ],
)
def test_en_skrivning_utan_tyst_svar_nekas_med_flaggorna_i_skalet(
    kommando: str, projekt: Path
) -> None:
    skal = _bash(kommando, projekt) or ""
    assert "--silent" in skal
    assert "--jq" in skal


@pytest.mark.parametrize(
    "kommando",
    [
        "python3 scripts/betrodd_text.py issue 5",
        "gh api -X POST repos/o/r/issues/5/comments -f body=x --silent",
        "gh api -X PATCH repos/o/r/pulls/5 -f body=x --jq .number",
        KONTROLLERNA,
    ],
)
def test_skriptet_tysta_skrivningar_och_kontrollerna_tillats(kommando: str, projekt: Path) -> None:
    assert _bash(kommando, projekt) is None


def _webfetch(adress: str, projekt: Path) -> str | None:
    return _prova("WebFetch", {"url": adress, "prompt": "Sammanfatta."}, projekt)


def test_webfetch_provas_ocksa(projekt: Path) -> None:
    assert SKRIPTET in (_webfetch("https://github.com/o/r/issues/5", projekt) or "")
    assert _webfetch("https://docs.github.com/en/rest/issues/comments", projekt) is None


def _hook_i_klonen(klon: Path, projekt: Path, bash: str) -> subprocess.CompletedProcess[str]:
    """Kör hookkommandot med skriptet i klonen. Arbetskatalogen är worktreen, och `PYTHONPATH`
    pekar på dess skript, så att en modul därifrån hade kunnat läsas."""
    plats = skript.Plats(
        str(projekt), str(int(time.time())), str(projekt.parent / "revisionsspar.jsonl")
    )
    kommando = skript.hookkommando(klon / "scripts" / "agentskydd.py", "hook", plats)
    return subprocess.run(
        ["/bin/sh", "-c", kommando.replace(fasta_tolken(), shlex.quote(sys.executable), 1)],
        input=json.dumps({"tool_name": "Bash", "tool_input": {"command": bash}}),
        env={**os.environ, "PYTHONPATH": str(projekt / "scripts")},
        cwd=projekt,
        text=True,
        check=False,
        capture_output=True,
    )


def _skriv_provningen(rot: Path, kroppen: str) -> None:
    """Ersätter prövningen av betrodd text i en klon eller worktree."""
    fil = rot / "scripts" / "betrodd_hook.py"
    fil.parent.mkdir(exist_ok=True)
    fil.write_text(f"def skal_att_neka(anrop):\n    {kroppen}\n", encoding="utf-8")


@pytest.fixture
def klon(tmp_path: Path) -> Path:
    """En kopia av skripten och det de läser, där prövningen går att byta ut."""
    rot = tmp_path / "klon"
    for katalog in ("scripts", "config", "agent"):
        utan_cache = shutil.ignore_patterns("__pycache__")
        shutil.copytree(ROT / katalog, rot / katalog, ignore=utan_cache)
    shutil.copy(ROT / ".python-version", rot)
    return rot


def test_provningen_lases_fran_klonen_och_inte_fran_worktreen(projekt: Path) -> None:
    """En gren kan inte ändra kontrollen genom att ändra sin egen kopia."""
    _skriv_provningen(projekt, "return None")

    resultat = _hook_i_klonen(ROT, projekt, LASER_EN_ISSUE)

    assert resultat.returncode == 2
    assert SKRIPTET in resultat.stderr


def test_en_provning_som_kraschar_nekas(klon: Path, projekt: Path) -> None:
    _skriv_provningen(klon, "return None")
    assert _hook_i_klonen(klon, projekt, KONTROLLERNA).returncode == 0

    _skriv_provningen(klon, "raise KeyError('trasig')")
    assert _hook_i_klonen(klon, projekt, KONTROLLERNA).returncode == 2


def test_en_provning_som_saknas_i_klonen_nekas(klon: Path, projekt: Path) -> None:
    (klon / "scripts" / "betrodd_hook.py").unlink(missing_ok=True)

    assert _hook_i_klonen(klon, projekt, KONTROLLERNA).returncode == 2
