"""Skriptet som publicerar agentgranskningen på PR:en (beslut R9 punkt 7, #78).

Skriptet körs från kommandoraden som i arbetsflödet, med granskarens svar i miljövariabeln
`GRANSKNING` och låtsas-`gh` (`lasgh.py`). När det körs i arbetsflödet prövas i
`test_agentgranskningens_publicering.py`.
"""

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from lasgh import (
    INGEN_KOMMENTAR,
    LANGSTA_KOMMENTAREN,
    REPOT,
    SOM_I_CI,
    UTAN_KONTAKT,
    anropen,
    kommentarerna,
    radkommentarerna,
    skriv_gh,
)
from test_granskarens_kommandon import GITHUBS, HEMLIGT, MASKEN, NYCKLARNA, TECKNEN

SKRIPTET = Path(__file__).resolve().parents[2] / "scripts" / "publicera_granskning.py"
COMMITEN = "0123456789abcdef0123456789abcdef01234567"
RUBRIKEN = "## Agentgranskning av 0123456"
MARKOREN = "## Agentgranskning"
INTE_SKICKADE = "### Radkommentarer som inte gick att skicka"
AVKORTAD = "*Texten är avkortad.*"
SAMMANFATTNINGEN = f"{RUBRIKEN}\n\n**Bedömning**: Ett fynd."
AVVISAD_RAD = 99


# --- Körningen ------------------------------------------------------------------------


@dataclass(frozen=True)
class Resultatet:
    koden: int
    loggen: str
    kommentarerna: list[dict[str, str]]
    radkommentarerna: list[dict[str, Any]]
    anropen: list[str]

    @property
    def texten(self) -> str:
        """Texten i den enda kommentaren."""
        assert self.koden == 0, self.loggen
        [kommentaren] = self.kommentarerna
        assert kommentaren["pr"] == "21"
        return kommentaren["text"].rstrip("\n")


@pytest.fixture(scope="module")
def gh_katalogen(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return skriv_gh(tmp_path_factory.mktemp("gh"))


@dataclass(frozen=True)
class Publiceringen:
    """Kör skriptet för PR 21 i en tom katalog. Katalogen `gh` ligger före `sokvagen` i PATH."""

    katalog: Path
    gh: Path
    sokvagen: str = os.environ["PATH"]

    def kor(self, granskningen: str | None, **svaren: Any) -> Resultatet:
        # Utan kontrollen ser ett skript som saknas ut som ett väntat fel från skriptet.
        assert SKRIPTET.exists(), f"{SKRIPTET.name} finns inte"
        svaret = self.katalog / "svar.json"
        svaret.write_text(json.dumps({"api": {}} | SOM_I_CI | svaren), encoding="utf-8")
        miljon = {
            **os.environ,
            "PATH": f"{self.gh}{os.pathsep}{self.sokvagen}",
            "LASGH_SVAR": str(svaret),
            "GH_TOKEN": "prov-token",
            "GH_REPO": REPOT,
            "GITHUB_REPOSITORY": REPOT,
        }
        miljon.pop("GRANSKNING", None)
        if granskningen is not None:
            miljon["GRANSKNING"] = granskningen
        korningen = subprocess.run(
            (sys.executable, "-E", "-s", str(SKRIPTET), "21", COMMITEN),
            cwd=self.katalog,
            env=miljon,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        return Resultatet(
            koden=korningen.returncode,
            loggen=korningen.stdout + korningen.stderr,
            kommentarerna=kommentarerna(self.katalog),
            radkommentarerna=radkommentarerna(self.katalog),
            anropen=anropen(self.katalog),
        )


@pytest.fixture
def publiceringen(tmp_path: Path, gh_katalogen: Path) -> Publiceringen:
    return Publiceringen(tmp_path, gh_katalogen)


def _post(rad: Any = 7, fil: Any = "src/pris.py", text: Any = "Fel pris.") -> dict[str, Any]:
    return {"fil": fil, "rad": rad, "text": text}


def _svaret(*radkommentarerna: Any, sammanfattning: Any = SAMMANFATTNINGEN) -> str:
    svaret = {"sammanfattning": sammanfattning, "radkommentarer": list(radkommentarerna)}
    return json.dumps(svaret, ensure_ascii=False)


# --- Sammanfattningen och radkommentarerna --------------------------------------------


def test_sammanfattningen_blir_en_kommentar(publiceringen: Publiceringen) -> None:
    resultatet = publiceringen.kor(_svaret())

    assert resultatet.texten == SAMMANFATTNINGEN
    assert resultatet.radkommentarerna == []


@pytest.mark.parametrize(
    "texten",
    ["Inga fynd.", "## Agentgranskning\n\nInga fynd.", "## Bedömning\n\nInga fynd."],
    ids=["utan rubrik", "utan commit", "en annan rubrik"],
)
def test_rubriken_satts_dit_nar_den_saknas(publiceringen: Publiceringen, texten: str) -> None:
    resultatet = publiceringen.kor(_svaret(sammanfattning=texten))

    assert resultatet.texten.splitlines()[0] == RUBRIKEN
    assert resultatet.texten.endswith("Inga fynd.")


def test_en_rubrik_med_en_commit_andras_inte(publiceringen: Publiceringen) -> None:
    texten = "## Agentgranskning av abc1234\n\nInga fynd."

    assert publiceringen.kor(_svaret(sammanfattning=texten)).texten == texten


def test_radkommentaren_skickas_pa_prens_commit_och_den_nya_sidan(
    publiceringen: Publiceringen,
) -> None:
    resultatet = publiceringen.kor(_svaret(_post()))

    assert resultatet.koden == 0, resultatet.loggen
    [kommentaren] = resultatet.radkommentarerna
    texten = kommentaren.pop("body")
    assert kommentaren == {
        "pr": "21",
        "path": "src/pris.py",
        "line": 7,
        "side": "RIGHT",
        "commit_id": COMMITEN,
    }
    assert texten.splitlines()[0] == MARKOREN
    assert texten.rstrip("\n").endswith("Fel pris.")


def test_den_forsta_raden_i_en_fil_gar_att_kommentera(publiceringen: Publiceringen) -> None:
    resultatet = publiceringen.kor(_svaret(_post(rad=1)))

    assert resultatet.texten == SAMMANFATTNINGEN
    assert [kommentaren["line"] for kommentaren in resultatet.radkommentarerna] == [1]


@pytest.mark.parametrize(
    ("texten", "antalet"),
    [(f"{MARKOREN}\n\nFel pris.", 1), (f"{RUBRIKEN}\n\nFel pris.", 2)],
    ids=["har markoren", "har en annan rubrik"],
)
def test_radkommentarens_markor_satts_bara_dit_nar_raden_saknas(
    publiceringen: Publiceringen, texten: str, antalet: int
) -> None:
    [kommentaren] = publiceringen.kor(_svaret(_post(text=texten))).radkommentarerna

    assert kommentaren["body"].splitlines()[0] == MARKOREN
    assert kommentaren["body"].count(MARKOREN) == antalet


def test_radkommentarerna_skickas_i_ordning_och_sammanfattningen_sist(
    publiceringen: Publiceringen,
) -> None:
    resultatet = publiceringen.kor(_svaret(_post(rad=7), _post(rad=3)))

    assert [kommentaren["line"] for kommentaren in resultatet.radkommentarerna] == [7, 3]
    assert resultatet.texten == SAMMANFATTNINGEN
    assert [anropet.split()[0] for anropet in resultatet.anropen] == ["api", "api", "pr"]


# --- Radkommentarer som GitHub avvisar ------------------------------------------------


def test_en_avvisad_radkommentar_star_sist_i_sammanfattningen(
    publiceringen: Publiceringen,
) -> None:
    """De andra skickas som vanligt, och jobbet blir inte rött."""
    poster = (_post(rad=AVVISAD_RAD, fil="a.py", text="Finns inte i diffen."), _post())

    resultatet = publiceringen.kor(_svaret(*poster), avvisade_rader=[AVVISAD_RAD])

    fore, _, efter = resultatet.texten.partition(INTE_SKICKADE)
    assert fore.rstrip("\n") == SAMMANFATTNINGEN
    assert "a.py:99" in efter
    assert "Finns inte i diffen." in efter
    assert "Fel pris." not in resultatet.texten
    assert [kommentaren["line"] for kommentaren in resultatet.radkommentarerna] == [7]


def test_alla_avvisade_radkommentarer_star_under_en_rubrik(publiceringen: Publiceringen) -> None:
    poster = (_post(rad=98, text="Det första."), _post(rad=99, text="Det andra."))

    resultatet = publiceringen.kor(_svaret(*poster), avvisade_rader=[98, 99])

    assert resultatet.texten.count(INTE_SKICKADE) == 1
    _, _, efter = resultatet.texten.partition(INTE_SKICKADE)
    delarna = ("src/pris.py:98", "Det första.", "src/pris.py:99", "Det andra.")
    platserna = [efter.find(delen) for delen in delarna]
    assert -1 not in platserna, efter
    assert platserna == sorted(platserna)


# --- Maskeringen ----------------------------------------------------------------------


@pytest.mark.parametrize("nyckeln", NYCKLARNA.values(), ids=NYCKLARNA.keys())
def test_nyckeln_maskeras_i_all_text(publiceringen: Publiceringen, nyckeln: str) -> None:
    """Sammanfattningen, en radkommentar och en radkommentar som GitHub avvisar."""
    poster = (_post(text=f"Ett '{nyckeln}' slut"), _post(AVVISAD_RAD, text=f"Två '{nyckeln}' slut"))
    svaret = _svaret(*poster, sammanfattning=f"{RUBRIKEN}\n\nTre '{nyckeln}' slut")

    resultatet = publiceringen.kor(svaret, avvisade_rader=[AVVISAD_RAD])

    [radkommentaren] = resultatet.radkommentarerna
    assert f"Ett '{MASKEN}' slut" in radkommentaren["body"]
    assert f"Två '{MASKEN}' slut" in resultatet.texten
    assert f"Tre '{MASKEN}' slut" in resultatet.texten
    assert nyckeln not in resultatet.texten + radkommentaren["body"] + resultatet.loggen


def test_nyckeln_maskeras_i_filens_namn(publiceringen: Publiceringen) -> None:
    poster = (_post(fil=f"src/{GITHUBS}"), _post(AVVISAD_RAD, fil=f"src/{GITHUBS}"))

    resultatet = publiceringen.kor(_svaret(*poster), avvisade_rader=[AVVISAD_RAD])

    assert f"src/{MASKEN}:99" in resultatet.texten
    assert TECKNEN not in json.dumps(resultatet.radkommentarerna)
    assert TECKNEN not in resultatet.texten


def test_nyckeln_maskeras_nar_json_skriver_tecknen_som_koder(publiceringen: Publiceringen) -> None:
    svaret = _svaret(sammanfattning=f"{RUBRIKEN}\n\n{GITHUBS}").replace("gh", "\\u0067h")

    assert publiceringen.kor(svaret).texten == f"{RUBRIKEN}\n\n{MASKEN}"


def test_nycklarna_maskeras_fore_avkortningen(publiceringen: Publiceringen) -> None:
    """Texten är längre än gränsen före maskeringen, men inte efter den."""
    texten = f"{RUBRIKEN}\n\n{'x' * 60_000}" + f" {GITHUBS}" * 400

    resultatet = publiceringen.kor(_svaret(sammanfattning=texten))

    assert resultatet.texten == texten.replace(GITHUBS, MASKEN)


# --- Tecken som inte går att skicka ---------------------------------------------------


def test_en_ensam_surrogat_blir_ett_fragetecken(publiceringen: Publiceringen) -> None:
    poster = [_post(text="Två \ud800 tecken")]
    svaret = {"sammanfattning": f"{RUBRIKEN}\n\nEtt \ud800 tecken", "radkommentarer": poster}

    resultatet = publiceringen.kor(json.dumps(svaret))

    assert resultatet.texten == f"{RUBRIKEN}\n\nEtt ? tecken"
    [kommentaren] = resultatet.radkommentarerna
    assert kommentaren["body"].endswith("Två ? tecken")


# --- Den längsta texten ---------------------------------------------------------------


def _med_langden(borjan: str, langden: int) -> str:
    return borjan + "x" * (langden - len(borjan))


def _kontrollera_avkortningen(texten: str, hela: str) -> None:
    assert len(texten) <= LANGSTA_KOMMENTAREN
    assert texten.rstrip("\n").endswith(AVKORTAD)
    assert texten.startswith(hela[:60_000])


def test_en_sammanfattning_pa_gransen_kortas_inte(publiceringen: Publiceringen) -> None:
    texten = _med_langden(f"{RUBRIKEN}\n\n", 65_536)

    assert publiceringen.kor(_svaret(sammanfattning=texten)).texten == texten


def test_en_for_lang_sammanfattning_kortas(publiceringen: Publiceringen) -> None:
    texten = _med_langden(f"{RUBRIKEN}\n\n", 65_537)

    resultatet = publiceringen.kor(_svaret(sammanfattning=texten))

    _kontrollera_avkortningen(resultatet.texten, texten)


def test_rubriken_som_satts_dit_raknas_i_langden(publiceringen: Publiceringen) -> None:
    resultatet = publiceringen.kor(_svaret(sammanfattning="x" * 65_536))

    _kontrollera_avkortningen(resultatet.texten, RUBRIKEN)


def test_en_for_lang_radkommentar_kortas(publiceringen: Publiceringen) -> None:
    texten = _med_langden(f"{MARKOREN}\n\n", 65_537)

    resultatet = publiceringen.kor(_svaret(_post(text=texten)))

    assert resultatet.texten == SAMMANFATTNINGEN
    [kommentaren] = resultatet.radkommentarerna
    _kontrollera_avkortningen(kommentaren["body"], texten)


# --- Ett svar som inte går att publicera ----------------------------------------------


def _kontrollera_felet(resultatet: Resultatet) -> None:
    """Svarskod 1 och ett meddelande som inte citerar svaret."""
    assert resultatet.koden == 1, resultatet.loggen
    assert resultatet.loggen.strip()
    assert "Traceback" not in resultatet.loggen
    assert HEMLIGT not in resultatet.loggen


def _utan(falten: dict[str, Any], faltet: str) -> dict[str, Any]:
    return {namn: varde for namn, varde in falten.items() if namn != faltet}


OGILTIGA = {
    "saknas": None,
    "tomt": "",
    "inte JSON": HEMLIGT,
    "avbrutet": _svaret(_post(text=HEMLIGT))[:-5],
    "for djupt": "[" * 100_000,
    "en lista": json.dumps([HEMLIGT]),
    "null": "null",
    "utan sammanfattning": json.dumps({"radkommentarer": [_post(text=HEMLIGT)]}),
    "utan radkommentarer": json.dumps({"sammanfattning": HEMLIGT}),
    "sammanfattningen ar tom": _svaret(_post(text=HEMLIGT), sammanfattning=""),
    "sammanfattningen ar blanksteg": _svaret(_post(text=HEMLIGT), sammanfattning=" \n"),
    "sammanfattningen ar en lista": _svaret(sammanfattning=[HEMLIGT]),
    "radkommentarer ar text": json.dumps({"sammanfattning": "x", "radkommentarer": HEMLIGT}),
    "posten ar text": _svaret(_post(), HEMLIGT),
    "posten saknar fil": _svaret(_post(), _utan(_post(text=HEMLIGT), "fil")),
    "posten saknar rad": _svaret(_post(), _utan(_post(text=HEMLIGT), "rad")),
    "posten saknar text": _svaret(_post(), _utan(_post(fil=HEMLIGT), "text")),
    "fil ar ett tal": _svaret(_post(), _post(fil=7, text=HEMLIGT)),
    "rad ar text": _svaret(_post(), _post(rad="7", text=HEMLIGT)),
    "rad ar 0": _svaret(_post(), _post(rad=0, text=HEMLIGT)),
    "rad ar negativ": _svaret(_post(), _post(rad=-1, text=HEMLIGT)),
    "rad ar ett decimaltal": _svaret(_post(), _post(rad=7.5, text=HEMLIGT)),
    "rad ar true": _svaret(_post(), _post(rad=True, text=HEMLIGT)),
    "text ar null": _svaret(_post(), _post(fil=HEMLIGT, text=None)),
}


@pytest.mark.parametrize("granskningen", OGILTIGA.values(), ids=OGILTIGA.keys())
def test_ett_svar_som_inte_foljer_schemat_publiceras_inte(
    publiceringen: Publiceringen, granskningen: str | None
) -> None:
    """Inte heller de radkommentarer som följer schemat."""
    resultatet = publiceringen.kor(granskningen)

    _kontrollera_felet(resultatet)
    assert resultatet.anropen == []


def test_en_sammanfattning_som_inte_gar_att_skicka_ger_svarskod_1(
    publiceringen: Publiceringen,
) -> None:
    texten = f"{RUBRIKEN}\n\n{HEMLIGT}"

    resultatet = publiceringen.kor(_svaret(sammanfattning=texten), **INGEN_KOMMENTAR)

    _kontrollera_felet(resultatet)
    assert resultatet.kommentarerna == []


def test_ett_fel_utan_statuskod_ger_svarskod_1(publiceringen: Publiceringen) -> None:
    """`gh` når inte GitHub, varken för radkommentaren eller för sammanfattningen."""
    svaret = _svaret(_post(text=HEMLIGT), sammanfattning=HEMLIGT)

    resultatet = publiceringen.kor(svaret, **UTAN_KONTAKT)

    _kontrollera_felet(resultatet)
    assert [anropet.split()[0] for anropet in resultatet.anropen] == ["api", "pr"]


def test_nar_gh_inte_gar_att_starta_blir_svarskoden_1(tmp_path: Path) -> None:
    utan_gh = Publiceringen(tmp_path, tmp_path / "finns-inte", sokvagen="/finns-inte")

    resultatet = utan_gh.kor(_svaret(_post(text=HEMLIGT), sammanfattning=HEMLIGT))

    _kontrollera_felet(resultatet)
    assert resultatet.anropen == []
