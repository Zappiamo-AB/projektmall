"""Raden `Klara uppgifter: …` i PR-texten: formerna som bockas av och de som ger en varning
(issue #52).

Proven kör `uppgifter.py bocka-av` med PR-texten i `PR_TEXT`, som `bocka-av.yml` gör efter merge.
"""

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

ROT = Path(__file__).resolve().parents[2]
SKRIPT = ROT / "scripts" / "uppgifter.py"
PR_MALLEN = ROT / ".github" / "pull_request_template.md"
VARNINGEN = "::warning::"

OPPNA = "## Fas 1\n\n- [ ] T001 Skapa projektet\n- [ ] T002 Skriv testet\n"
T001_KLAR = OPPNA.replace("- [ ] T001", "- [X] T001")


@dataclass(frozen=True)
class Avbockningen:
    svarskod: int
    tasks: str
    varningar: list[str]


def _bocka_av(katalog: Path, pr_text: str) -> Avbockningen:
    """Kör kommandot i ett projekt där T001 och T002 är öppna."""
    tasks = katalog / "specs" / "001-prov" / "tasks.md"
    tasks.parent.mkdir(parents=True)
    tasks.write_text(OPPNA, encoding="utf-8")
    korningen = subprocess.run(
        (sys.executable, str(SKRIPT), "bocka-av"),
        cwd=katalog,
        env=os.environ | {"PR_TEXT": pr_text},
        capture_output=True,
        text=True,
        check=False,
    )
    raderna = (korningen.stdout + korningen.stderr).splitlines()
    return Avbockningen(
        svarskod=korningen.returncode,
        tasks=tasks.read_text(encoding="utf-8"),
        varningar=[rad for rad in raderna if rad.startswith(VARNINGEN)],
    )


def _i_en_pr_text(raden: str) -> str:
    return f"## Vad och varför\n\nEn mening.\n\n{raden}\n\nRefs #21\n"


@pytest.mark.parametrize(
    "raden",
    ["Klara uppgifter: T001", "**Klara uppgifter:** T001", "**Klara uppgifter**: T001"],
    ids=["utan_fetstil", "kolon_i_fetstilen", "kolon_utanfor_fetstilen"],
)
def test_en_godtagen_form_bockas_av_utan_varning(tmp_path: Path, raden: str) -> None:
    svar = _bocka_av(tmp_path, _i_en_pr_text(raden))
    assert svar == Avbockningen(svarskod=0, tasks=T001_KLAR, varningar=[])


@pytest.mark.parametrize(
    "raden",
    ["- Klara uppgifter: T001", "Klara uppgifter T001", "**Klara uppgifter** T001"],
    ids=["i_en_lista", "utan_kolon", "fetstil_utan_kolon"],
)
def test_en_annan_form_ger_en_varning_och_ingen_avbockning(tmp_path: Path, raden: str) -> None:
    """Jobbet förblir grönt: svarskoden är 0."""
    svar = _bocka_av(tmp_path, _i_en_pr_text(raden))
    assert (svar.svarskod, svar.tasks, len(svar.varningar)) == (0, OPPNA, 1), svar


def test_en_annan_form_ger_en_varning_ocksa_nar_en_godtagen_rad_finns(tmp_path: Path) -> None:
    pr_text = _i_en_pr_text("Klara uppgifter: T001\n- Klara uppgifter: T002")
    svar = _bocka_av(tmp_path, pr_text)
    assert (svar.svarskod, svar.tasks, len(svar.varningar)) == (0, T001_KLAR, 1), svar


@pytest.mark.parametrize(
    "texten",
    [
        "PR:en saknade raden Klara uppgifter T001 i texten.",
        "Klara uppgifterna T001 och T002 beskrivs i planen.",
        "<!-- Klara uppgifter T001 -->",
        "<!--\nKlara uppgifter T001\n- Klara uppgifter: T002\n-->",
        "En mening. <!-- Kommentaren börjar här\nKlara uppgifter T001\noch slutar här. -->",
    ],
    ids=["mitt_i_en_mening", "langre_ord", "kommentar", "flera_rader", "efter_text"],
)
def test_text_som_inte_ar_raden_ger_ingen_varning(tmp_path: Path, texten: str) -> None:
    svar = _bocka_av(tmp_path, _i_en_pr_text(texten))
    assert svar == Avbockningen(svarskod=0, tasks=OPPNA, varningar=[])


@pytest.mark.parametrize("radslutet", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_pr_mallen_som_inte_ar_ifylld_ger_ingen_varning(tmp_path: Path, radslutet: str) -> None:
    """GitHub sparar en PR-text som skrivs i webbläsaren med CRLF."""
    pr_text = PR_MALLEN.read_text(encoding="utf-8").replace("\n", radslutet)
    svar = _bocka_av(tmp_path, pr_text)
    assert svar == Avbockningen(svarskod=0, tasks=OPPNA, varningar=[])
