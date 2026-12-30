"""Raden `Klara uppgifter: …` i PR-texten: formerna som bockas av och de som ger en varning
(issue #52), och raden i en HTML-kommentar över flera rader (issue #69).

Proven kör `uppgifter.py bocka-av` med PR-texten i `PR_TEXT`, som `bocka-av.yml` gör efter merge.
"""

import os
import subprocess
import sys
from dataclasses import dataclass, field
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
    stdout: str = field(default="", compare=False)
    stderr: str = field(default="", compare=False)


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
        stdout=korningen.stdout,
        stderr=korningen.stderr,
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
    [
        "- Klara uppgifter: T001",
        "1. Klara uppgifter: T001",
        "- 1. Klara uppgifter: T001",
        "- [ ] Klara uppgifter: T001",
        "- [x] Klara uppgifter: T001",
        "- [X] **Klara uppgifter:** T001",
        "> Klara uppgifter: T001",
        "## Klara uppgifter: T001",
        "__Klara uppgifter:__ T001",
        "Klara uppgifter T001",
        "**Klara uppgifter** T001",
        "Klara uppgifter**: T001",
        "<!-- x -->Klara uppgifter: T001",
    ],
    ids=[
        "i_en_lista",
        "i_en_numrerad_lista",
        "listnummer_efter_ett_streck",
        "tom_ruta",
        "ikryssad_ruta",
        "ikryssad_ruta_med_fetstil",
        "i_ett_citat",
        "som_rubrik",
        "fetstil_med_understreck",
        "utan_kolon",
        "fetstil_utan_kolon",
        "fetstil_som_inte_borjar",
        "efter_en_kommentar",
    ],
)
def test_en_annan_form_ger_en_varning_och_ingen_avbockning(tmp_path: Path, raden: str) -> None:
    """Jobbet förblir grönt: svarskoden är 0."""
    svar = _bocka_av(tmp_path, _i_en_pr_text(raden))
    assert (svar.svarskod, svar.tasks, len(svar.varningar)) == (0, OPPNA, 1), svar


def test_en_annan_form_ger_en_varning_ocksa_nar_en_godtagen_rad_finns(tmp_path: Path) -> None:
    pr_text = _i_en_pr_text("Klara uppgifter: T001\n- Klara uppgifter: T002")
    svar = _bocka_av(tmp_path, pr_text)
    assert (svar.svarskod, svar.tasks, len(svar.varningar)) == (0, T001_KLAR, 1), svar


def test_varningen_skriver_inte_ut_nagot_ur_raden(tmp_path: Path) -> None:
    """PR-texten kan innehålla egna arbetsflödeskommandon. Båda strömmarna är därför desamma,
    vad som än står på raden."""
    ofarlig = _bocka_av(tmp_path / "ofarlig", _i_en_pr_text("- Klara uppgifter: T001"))
    med_kommando = _bocka_av(
        tmp_path / "med_kommando", _i_en_pr_text("- Klara uppgifter ::error::Påhittat fel T777")
    )
    assert len(med_kommando.varningar) == 1
    assert (med_kommando.stdout, med_kommando.stderr) == (ofarlig.stdout, ofarlig.stderr)
    assert "::error::" not in med_kommando.stdout + med_kommando.stderr


@pytest.mark.parametrize(
    "ovriga_rader",
    ["", "Klara uppgifter: T001\n"],
    ids=["ingen_godtagen_rad", "en_godtagen_rad"],
)
def test_varningen_star_pa_stderr_och_en_mening_pa_stdout(
    tmp_path: Path, ovriga_rader: str
) -> None:
    """`bocka-av.yml` skickar stdout till sammanfattningen, där ett kommando blir rå text. Meningen
    är det som tillkommer på stdout jämfört med samma PR-text utan den avvikande raden."""
    utan = _bocka_av(tmp_path / "utan", _i_en_pr_text(ovriga_rader))
    med = _bocka_av(tmp_path / "med", _i_en_pr_text(f"{ovriga_rader}- Klara uppgifter: T002"))
    assert "::" not in med.stdout
    assert [rad.startswith(VARNINGEN) for rad in med.stderr.splitlines()] == [True]
    [meningen] = set(med.stdout.splitlines()) - set(utan.stdout.splitlines())
    assert "Klara uppgifter" in meningen


@pytest.mark.parametrize(
    "texten",
    [
        "PR:en saknade raden Klara uppgifter T001 i texten.",
        "x Klara uppgifter T001",
        "Alla Klara uppgifter T001 är med.",
        "Klara uppgifterna T001 och T002 beskrivs i planen.",
        "<!-- Klara uppgifter T001 -->",
        "<!--\nKlara uppgifter T001\n- Klara uppgifter: T002\n-->",
        "En mening. <!-- Kommentaren börjar här\nKlara uppgifter T001\noch slutar här. -->",
        "<!-- Kommentaren stängs inte\nKlara uppgifter T001",
    ],
    ids=[
        "mitt_i_en_mening",
        "efter_en_bokstav",
        "efter_ett_ord",
        "langre_ord",
        "kommentar",
        "flera_rader",
        "efter_text",
        "kommentar_som_inte_stangs",
    ],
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


@pytest.mark.parametrize(
    "texten",
    [
        "<!--\nKlara uppgifter: T001\n-->",
        "<!--\n**Klara uppgifter:** T001\n-->",
        "<!--\n**Klara uppgifter**: T001\n-->",
        "<!--\r\nKlara uppgifter: T001\r\n-->",
    ],
    ids=["utan_fetstil", "kolon_i_fetstilen", "kolon_utanfor_fetstilen", "crlf"],
)
def test_en_godtagen_rad_i_en_kommentar_bockas_inte_av(tmp_path: Path, texten: str) -> None:
    svar = _bocka_av(tmp_path, _i_en_pr_text(texten))
    assert svar == Avbockningen(svarskod=0, tasks=OPPNA, varningar=[])


@pytest.mark.parametrize(
    "texten",
    [
        "<!--\nEn mening.\n-->\nKlara uppgifter: T001",
        "<!--\nKlara uppgifter: T002\n-->\nKlara uppgifter: T001",
        "Klara uppgifter: T001 <!-- T002\nblir klar senare. -->",
        "Klara uppgifter: T001 <!-- Nästa PR:\nKlara uppgifter: T002\n-->",
        "En mening. <!-- Kommentaren stängs inte\nKlara uppgifter: T001",
    ],
    ids=[
        "efter_en_kommentar",
        "efter_en_kommentar_med_en_godtagen_rad",
        "fore_en_kommentar_med_id",
        "fore_en_kommentar_med_en_godtagen_rad",
        "efter_en_kommentar_som_inte_stangs",
    ],
)
def test_bara_id_utanfor_kommentaren_bockas_av(tmp_path: Path, texten: str) -> None:
    """En kommentar som inte stängs döljer bara resten av sin egen rad vid avbockningen."""
    svar = _bocka_av(tmp_path, _i_en_pr_text(texten))
    assert svar == Avbockningen(svarskod=0, tasks=T001_KLAR, varningar=[])
