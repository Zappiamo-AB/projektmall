"""Skriptet som visar granskarens kommandon i körningens logg (beslut R9 punkt 7, #70).

Skriptet körs från kommandoraden med en fil i samma form som action:ens `execution_file`: en
JSON-lista med meddelanden. När steget körs i arbetsflödet prövas i
`test_agentgranskningens_sista_steg.py`.
"""

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

SKRIPTET = Path(__file__).resolve().parents[2] / "scripts" / "granskarens_kommandon.py"
MASKEN = "[MASKERAD]"
STARTEN = re.compile(r"::stop-commands::(\S+)")
HEMLIGT = "Hemlig text som bara står i filen"

# Påhittade nycklar. De byggs av delar, så att GitHubs hemlighetsskanning inte larmar.
TECKNEN = "aB3dE6gH9jK2mN5pQ8sT1vW4yZ7bC0eF3hJ6"
JWT = ".".join(("ey" + "J" + TECKNEN, "ey" + "J" + TECKNEN[::-1], TECKNEN[:20] + "-_" + TECKNEN))
GITHUBS = "gh" + "p_" + TECKNEN
NYCKLARNA = {
    "ghp": GITHUBS,
    "gho": "gh" + "o_" + TECKNEN,
    "ghu": "gh" + "u_" + TECKNEN,
    "ghs": "gh" + "s_" + TECKNEN,
    # Formatet sedan april 2026: ghs_<appens id>_<JWT>.
    "ghs med JWT": "gh" + "s_" + "123456_" + JWT,
    "ghr": "gh" + "r_" + TECKNEN,
    "github_pat": "github" + "_pat_" + TECKNEN[:22] + "_" + TECKNEN + TECKNEN[:23],
    "Anthropic": "sk-" + "ant-" + "oat01-" + TECKNEN + "-_" + TECKNEN + "AA",
    "AWS AKIA": "AK" + "IA" + "ABCDEFGH23456723",
    "AWS ASIA": "AS" + "IA" + "ABCDEFGH23456723",
    "Slack xoxb": "xo" + "xb-" + "123456789012-123456789012-" + TECKNEN[:24],
    "Slack xoxp": "xo" + "xp-" + "123456789012-123456789012-" + TECKNEN[:24],
    "JWT": JWT,
}


# --- Filen från action:en -------------------------------------------------------------


def _anrop(id_: str, verktyget: str, **uppgiften: str) -> dict[str, Any]:
    delen = {"type": "tool_use", "id": id_, "name": verktyget, "input": uppgiften}
    return {"type": "assistant", "message": {"role": "assistant", "content": [delen]}}


def _svar(id_: str, texten: str) -> dict[str, Any]:
    delen = {"type": "tool_result", "tool_use_id": id_, "content": texten}
    return {"type": "user", "message": {"role": "user", "content": [delen]}}


def _slut(*nekade: dict[str, Any]) -> dict[str, Any]:
    """Slutmeddelandet, där anropen i `nekade` nekades."""
    delarna = [anropet["message"]["content"][0] for anropet in nekade]
    nekandena = [
        {"tool_name": delen["name"], "tool_use_id": delen["id"], "tool_input": delen["input"]}
        for delen in delarna
    ]
    return {"type": "result", "subtype": "success", "permission_denials": nekandena}


def _kor_med_filen(filen: Path, *flaggorna: str) -> subprocess.CompletedProcess[str]:
    # Utan kontrollen ser ett skript som saknas ut som ett väntat fel från skriptet.
    assert SKRIPTET.exists(), f"{SKRIPTET.name} finns inte"
    return subprocess.run(
        (sys.executable, "-I", str(SKRIPTET), *flaggorna, str(filen)),
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def _utskriften(katalog: Path, *meddelandena: Any) -> str:
    filen = katalog / "utskrift.json"
    filen.write_text(json.dumps(meddelandena), encoding="utf-8")
    korningen = _kor_med_filen(filen)
    assert korningen.returncode == 0, korningen.stderr
    assert korningen.stderr == ""
    return korningen.stdout


def _markoren(utskriften: str) -> str:
    traffen = STARTEN.search(utskriften)
    assert traffen, utskriften
    return traffen[1]


def _raderna(utskriften: str) -> list[str]:
    """Raderna mellan `::stop-commands::<markör>` och `::<markör>::`, utan antalen."""
    rader = [rad.rstrip(" ") for rad in utskriften.split("\n")]
    markoren = _markoren(utskriften)
    borjan, slutet = rader.index(f"::stop-commands::{markoren}"), rader.index(f"::{markoren}::")
    return [rad for rad in rader[borjan + 1 : slutet] if not rad.startswith("Använda: ")]


def _enda_raden(katalog: Path, anropet: dict[str, Any]) -> str:
    [raden] = _raderna(_utskriften(katalog, anropet, _slut()))
    return raden


# --- Raderna och antalen --------------------------------------------------------------


def test_anropen_star_i_ordning_med_antalen_sist(tmp_path: Path) -> None:
    nekat = _anrop("b", "Bash", command="gh pr view 21")
    utskriften = _utskriften(
        tmp_path,
        _anrop("a", "Bash", command="gh pr diff 21"),
        nekat,
        _anrop("c", "Read", file_path="README.md"),
        _slut(nekat),
    )

    assert _raderna(utskriften) == [
        "använt: Bash gh pr diff 21",
        "nekat: Bash gh pr view 21",
        "använt: Read README.md",
    ]
    assert "Använda: 2. Nekade: 1." in utskriften.splitlines()
    assert utskriften.index("Använda: ") > utskriften.index("använt: Read")


def test_ett_nekat_anrop_utan_eget_meddelande_star_efter_de_andra(tmp_path: Path) -> None:
    """Anropet finns bara i `permission_denials`, och uppgiften maskeras också där."""
    nekat = _anrop("a", "Bash", command="git push")
    bara_i_slutet = _anrop("b", "Bash", command=f"echo {GITHUBS}\n{HEMLIGT}")

    utskriften = _utskriften(
        tmp_path,
        nekat,
        _anrop("c", "Bash", command="git log"),
        _slut(bara_i_slutet, nekat),
    )

    assert _raderna(utskriften) == [
        "nekat: Bash git push",
        "använt: Bash git log",
        f"nekat: Bash echo {MASKEN}",
    ]
    assert "Använda: 1. Nekade: 2." in utskriften.splitlines()


def test_flera_anrop_i_samma_meddelande_far_var_sin_rad(tmp_path: Path) -> None:
    meddelandet = _anrop("a", "Bash", command="git log")
    det_andra = _anrop("b", "Bash", command="git diff")
    meddelandet["message"]["content"] += det_andra["message"]["content"]

    utskriften = _utskriften(tmp_path, meddelandet, _slut())

    assert _raderna(utskriften) == ["använt: Bash git log", "använt: Bash git diff"]
    assert "Använda: 2. Nekade: 0." in utskriften.splitlines()


def test_utan_slutmeddelandet_ar_de_nekade_okanda(tmp_path: Path) -> None:
    utskriften = _utskriften(tmp_path, _anrop("a", "Bash", command="git log"))

    assert _raderna(utskriften) == ["använt: Bash git log"]
    vantat = "Använda: 1. Nekade: okänt, slutmeddelandet saknas."
    assert vantat in utskriften.splitlines()


@pytest.mark.parametrize(
    ("anropet", "raden"),
    [
        (_anrop("a", "Bash", command="git log\ngit diff", description="x"), "Bash git log"),
        (_anrop("a", "Read", file_path="docs/drift.md", limit="7"), "Read docs/drift.md"),
        (_anrop("a", "Grep", pattern="def main", output_mode="content"), "Grep def main"),
        (_anrop("a", "Glob", pattern="**/*.py"), "Glob **/*.py"),
        (_anrop("a", "Write", file_path="a.txt", content=HEMLIGT), "Write"),
        (_anrop("a", "mcp__prov__kommentera", body=HEMLIGT), "mcp__prov__kommentera"),
    ],
    ids=["Bash", "Read", "Grep", "Glob", "Write", "mcp"],
)
def test_uppgiften_per_verktyg(tmp_path: Path, anropet: dict[str, Any], raden: str) -> None:
    assert _enda_raden(tmp_path, anropet) == f"använt: {raden}"


@pytest.mark.parametrize("borjan", ["\n", "\n\n"], ids=["en tom rad", "tva tomma rader"])
def test_tomma_rader_forst_i_kommandot_hoppas_over(tmp_path: Path, borjan: str) -> None:
    raden = _enda_raden(tmp_path, _anrop("a", "Bash", command=f"{borjan}git log\ngit diff"))

    assert raden == "använt: Bash git log"


@pytest.mark.parametrize("verktyget", ["Grep", "Glob"])
def test_sokningens_path_star_efter_pattern(tmp_path: Path, verktyget: str) -> None:
    raden = _enda_raden(tmp_path, _anrop("a", verktyget, pattern="*prov*", path="scripts"))

    assert raden == f"använt: {verktyget} *prov* scripts"


# --- Det som aldrig får skrivas ut ----------------------------------------------------


def test_svar_text_och_prompt_skrivs_aldrig_ut(tmp_path: Path) -> None:
    granskarens_text = _anrop("a", "Bash", command=f"gh pr comment 21 --body '\n{HEMLIGT}'")
    granskarens_text["message"]["content"][:0] = [
        {"type": "thinking", "thinking": HEMLIGT},
        {"type": "text", "text": HEMLIGT},
    ]

    utskriften = _utskriften(
        tmp_path,
        {"type": "system", "subtype": "init", "cwd": HEMLIGT},
        {"type": "user", "message": {"role": "user", "content": HEMLIGT}},
        granskarens_text,
        _svar("a", HEMLIGT),
        _slut() | {"result": HEMLIGT, "structured_output": {"sammanfattning": HEMLIGT}},
    )

    assert _raderna(utskriften) == ["använt: Bash gh pr comment 21 --body '"]
    assert HEMLIGT not in utskriften


@pytest.mark.parametrize("nyckeln", NYCKLARNA.values(), ids=NYCKLARNA.keys())
def test_nyckeln_maskeras(tmp_path: Path, nyckeln: str) -> None:
    raden = _enda_raden(tmp_path, _anrop("a", "Bash", command=f"echo '{nyckeln}' slut"))

    assert raden == f"använt: Bash echo '{MASKEN}' slut"


@pytest.mark.parametrize(
    ("verktyget", "faltet"),
    [("Read", "file_path"), ("Grep", "pattern"), ("Glob", "pattern")],
)
def test_nyckeln_maskeras_i_alla_uppgifter(tmp_path: Path, verktyget: str, faltet: str) -> None:
    raden = _enda_raden(tmp_path, _anrop("a", verktyget, **{faltet: f"x/{GITHUBS}/y"}))

    assert raden == f"använt: {verktyget} x/{MASKEN}/y"


def test_nyckeln_maskeras_i_sokningens_path(tmp_path: Path) -> None:
    utskriften = _utskriften(tmp_path, _anrop("a", "Grep", pattern="x", path=GITHUBS), _slut())

    assert MASKEN in utskriften
    assert TECKNEN not in utskriften


def test_nyckeln_maskeras_i_ett_nekat_kommando(tmp_path: Path) -> None:
    adressen = "https://x-access-token:{}@github.com/Exempel/projektet"
    nekat = _anrop("a", "Bash", command=f"git push {adressen.format(GITHUBS)}")

    utskriften = _utskriften(tmp_path, nekat, _slut(nekat))

    assert _raderna(utskriften) == [f"nekat: Bash git push {adressen.format(MASKEN)}"]


# --- Avkortningen och styrtecknen -----------------------------------------------------


@pytest.mark.parametrize("platsen", [170, 185, 190, 196])
def test_nyckeln_over_gransen_maskeras_fore_avkortningen(tmp_path: Path, platsen: int) -> None:
    """Nyckeln börjar före tecken 200 och slutar efter det."""
    fore = "x" * (platsen - 1) + " "

    raden = _enda_raden(tmp_path, _anrop("a", "Bash", command=fore + GITHUBS))

    uppgiften = raden.removeprefix("använt: Bash ")
    assert uppgiften.startswith(fore)
    assert "gh" not in uppgiften
    assert len(uppgiften) <= 200


@pytest.mark.parametrize(
    ("langden", "vantat"), [(200, "x" * 200), (201, "x" * 199 + "…")], ids=["200", "201"]
)
def test_uppgiften_kortas_till_200_tecken(tmp_path: Path, langden: int, vantat: str) -> None:
    raden = _enda_raden(tmp_path, _anrop("a", "Bash", command="x" * langden))

    assert raden == f"använt: Bash {vantat}"


@pytest.mark.parametrize("tecknet", ["\n", "\r", "\t", "\0", "\x1b", "\x7f", "\x85"], ids=ascii)
def test_styrtecken_blir_blanksteg(tmp_path: Path, tecknet: str) -> None:
    raden = _enda_raden(tmp_path, _anrop("a", "Read", file_path=f"a{tecknet}b"))

    assert raden == "använt: Read a b"


# --- Runnern styrs inte av ett kommando -----------------------------------------------


def test_en_runnerrad_i_ett_kommando_star_mellan_markorerna(tmp_path: Path) -> None:
    """Runnern läser `::` först på en rad, och `##[` var som helst på den."""
    utskriften = _utskriften(
        tmp_path,
        _anrop("a", "Bash", command="##[error]prov"),
        _anrop("b", "Bash", command="echo\n::error::prov"),
        _anrop("c", "Read", file_path="x\n::add-mask::prov"),
        _slut(),
    )

    assert _raderna(utskriften) == [
        "använt: Bash ##[error]prov",
        "använt: Bash echo",
        "använt: Read x ::add-mask::prov",
    ]
    markoren = _markoren(utskriften)
    runnerns = [rad for rad in utskriften.splitlines() if rad.lstrip().startswith("::")]
    assert runnerns == [f"::stop-commands::{markoren}", f"::{markoren}::"]
    assert utskriften.count("##[") == 1


def test_markoren_ar_ny_for_varje_korning(tmp_path: Path) -> None:
    anropet = _anrop("a", "Bash", command="git log")

    markorerna = {_markoren(_utskriften(tmp_path, anropet, _slut())) for _ in range(3)}

    assert len(markorerna) == 3


# --- En fil som inte går att läsa -----------------------------------------------------


def _kontrollera_felet(filen: Path, *flaggorna: str) -> None:
    korningen = _kor_med_filen(filen, *flaggorna)

    assert korningen.returncode == 1
    allt = korningen.stdout + korningen.stderr
    assert allt.strip()
    assert "Traceback" not in allt
    assert HEMLIGT not in allt


FLAGGORNA = pytest.mark.parametrize("flaggorna", [(), ("--svaret",)], ids=["loggen", "svaret"])


@FLAGGORNA
def test_en_fil_som_saknas_ger_ett_fel(tmp_path: Path, flaggorna: tuple[str, ...]) -> None:
    _kontrollera_felet(tmp_path / "saknas.json", *flaggorna)


@FLAGGORNA
@pytest.mark.parametrize(
    "innehallet",
    [
        b"",
        f'[{{"type": "user", "message": "{HEMLIGT}"'.encode(),
        json.dumps({"type": HEMLIGT}).encode(),
        HEMLIGT.encode("utf-16"),
    ],
    ids=["tom", "avbruten", "inte en lista", "inte utf-8"],
)
def test_en_fil_som_inte_gar_att_tolka_ger_ett_fel_utan_innehallet(
    tmp_path: Path, innehallet: bytes, flaggorna: tuple[str, ...]
) -> None:
    filen = tmp_path / "utskrift.json"
    filen.write_bytes(innehallet)

    _kontrollera_felet(filen, *flaggorna)


# --- Oväntade delar i en giltig lista -------------------------------------------------


def _fran_granskaren(innehallet: object) -> dict[str, Any]:
    return {"type": "assistant", "message": {"role": "assistant", "content": innehallet}}


def _bash(indata: object) -> dict[str, Any]:
    return _fran_granskaren([{"type": "tool_use", "id": "b", "name": "Bash", "input": indata}])


@pytest.mark.parametrize(
    ("det_ovantade", "raderna"),
    [
        (HEMLIGT, []),
        (None, []),
        ({"type": "assistant", "message": HEMLIGT}, []),
        (_fran_granskaren(HEMLIGT), []),
        (_fran_granskaren(None), []),
        (_fran_granskaren([HEMLIGT]), []),
        (_bash(HEMLIGT), ["använt: Bash"]),
        (_bash({"command": [HEMLIGT]}), ["använt: Bash"]),
    ],
    ids=[
        "meddelandet ar text",
        "meddelandet ar null",
        "message ar text",
        "content ar text",
        "content ar null",
        "delen ar text",
        "input ar text",
        "command ar en lista",
    ],
)
def test_ovantade_delar_hoppas_over_och_resten_visas(
    tmp_path: Path, det_ovantade: object, raderna: list[str]
) -> None:
    """Ett anrop med en oväntad uppgift visas med bara verktygets namn."""
    fore = _anrop("a", "Bash", command="git log")
    efter = _anrop("c", "Read", file_path="README.md")

    utskriften = _utskriften(tmp_path, fore, det_ovantade, efter, _slut(efter))

    assert _raderna(utskriften) == ["använt: Bash git log", *raderna, "nekat: Read README.md"]
    assert f"Använda: {1 + len(raderna)}. Nekade: 1." in utskriften.splitlines()
    assert HEMLIGT not in utskriften


# --- Granskarens svar, med --svaret ---------------------------------------------------


def _svaret_fran_skriptet(katalog: Path, svaret: object) -> Any:
    """Det skriptet skriver: bara svaret, som JSON på en rad."""
    filen = katalog / "utskrift.json"
    slutet = _slut() | {"result": HEMLIGT, "structured_output": svaret}
    filen.write_text(json.dumps([_anrop("a", "Bash", command="x"), slutet]), encoding="utf-8")
    korningen = _kor_med_filen(filen, "--svaret")
    assert korningen.returncode == 0, korningen.stderr
    assert korningen.stderr == ""
    assert korningen.stdout.endswith("\n")
    assert korningen.stdout.count("\n") == 1
    return json.loads(korningen.stdout)


def _ett_svar(texten: str) -> dict[str, Any]:
    posten = {"fil": f"src/{texten}", "rad": 7, "text": f"Två '{texten}' slut"}
    return {"sammanfattning": f"Ett '{texten}' slut", "radkommentarer": [posten]}


def test_svaret_skrivs_oforandrat_pa_en_rad(tmp_path: Path) -> None:
    """Radbrytningar och långa texter är kvar."""
    svaret = _ett_svar("Första raden\r\nandra raden med å, ä och ö " + "x" * 1000)

    assert _svaret_fran_skriptet(tmp_path, svaret) == svaret


@pytest.mark.parametrize("nyckeln", NYCKLARNA.values(), ids=NYCKLARNA.keys())
def test_nyckeln_maskeras_i_svarets_alla_textfalt(tmp_path: Path, nyckeln: str) -> None:
    assert _svaret_fran_skriptet(tmp_path, _ett_svar(nyckeln)) == _ett_svar(MASKEN)


def test_nyckeln_maskeras_ocksa_utanfor_schemats_falt(tmp_path: Path) -> None:
    svaret = _ett_svar("x") | {"annat": {"lista": [[GITHUBS], 7, None, True]}, GITHUBS: "y"}

    resultatet = _svaret_fran_skriptet(tmp_path, svaret)

    assert TECKNEN not in json.dumps(resultatet)


def test_en_ensam_surrogat_i_svaret_gar_att_skriva(tmp_path: Path) -> None:
    resultatet = _svaret_fran_skriptet(tmp_path, _ett_svar("före \ud800 efter"))

    assert "efter' slut" in resultatet["sammanfattning"]


@pytest.mark.parametrize(
    "meddelandena",
    [
        [_anrop("a", "Bash", command=HEMLIGT)],
        [_slut() | {"result": HEMLIGT}],
        [_slut() | {"result": HEMLIGT, "structured_output": None}],
    ],
    ids=["utan slutmeddelande", "utan svar", "svaret ar null"],
)
def test_ett_svar_som_saknas_ger_ett_fel(tmp_path: Path, meddelandena: list[Any]) -> None:
    filen = tmp_path / "utskrift.json"
    filen.write_text(json.dumps(meddelandena), encoding="utf-8")

    _kontrollera_felet(filen, "--svaret")
    assert _kor_med_filen(filen, "--svaret").stdout == ""
