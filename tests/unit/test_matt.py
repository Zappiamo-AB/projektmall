"""Måtten i varje PR och historiken efter merge (beslut R8).

`scripts/matt.py` bygger kommentaren som CI skriver på PR:en och lägger till en rad i
`docs/matt/historik.json` efter varje merge. Funktionerna prövas utan nät:

- `kommentar(matten, historiken, lanken)` ger kommentarens Markdown: den dolda markören
  `MARKOR`, en tabell med PR:ens värde, värdet på `main` (historikens sista rad) och
  skillnaden, och trendgrafer i Mermaid (`xychart-beta`) över de senaste 20 mergarna och
  PR:ens värde, och en länk till jobbets sammanfattning.
- `kommentar_att_uppdatera(kommentarerna)` väljer bland PR:ens kommentarer från GitHubs API
  den som har markören och är skriven av `github-actions[bot]`, eller `None`.
- `lagg_till_i_historiken(fil, commit=, datum=, pr=, matten=)` lägger till en rad i
  historiken med nycklarna `commit`, `datum`, `pr` och `matt`.

Ett mått som saknas är `None`.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import matt as skript

ROT = Path(__file__).resolve().parents[2]
SKRIPTET = ROT / "scripts" / "matt.py"

LANKEN = "https://github.com/exempel/projekt/actions/runs/1234"
CI = "github-actions[bot]"
AGAREN = "agaren"

PR_MATTEN: dict[str, float | int | None] = {
    "tackning": 87.4,
    "tackning_alla": 41.2,
    "scenarier_med_test": 95,
    "luckor": 30,
    "avvikelser": 3,
    "cykler": 1,
    "beroenden": 13,
    "par": 2,
    "dubbletter": 7,
}

MAIN_MATTEN: dict[str, float | int | None] = {
    "tackning": 86.9,
    "tackning_alla": 39.0,
    "scenarier_med_test": 90,
    "luckor": 32,
    "avvikelser": 3,
    "cykler": 0,
    "beroenden": 12,
    "par": 2,
    "dubbletter": 4,
}

# (måttet, PR:ens värde, värdet på main, skillnaden) som mönster för tabellens celler.
RADERNA_I_TABELLEN = [
    ("tackning", r"87[.,]4", r"86[.,]9", r"\+?0[.,]5"),
    ("scenarier_med_test", r"95", r"90", r"\+?5"),
    ("luckor", r"30", r"32", r"[-−]2"),
    ("cykler", r"1", r"0", r"\+?1"),
    ("beroenden", r"13", r"12", r"\+?1"),
    ("dubbletter", r"7", r"4", r"\+?3"),
]


# Linjerna i graferna när alla mått finns: två för täckningen och fyra för arkitekturen.
ANTAL_LINJER = 6


def _rad(nummer: int, matten: dict[str, float | int | None]) -> dict[str, Any]:
    return {"commit": f"{nummer:040x}", "datum": "2026-12-19", "pr": 100 + nummer, "matt": matten}


def _main_i_mergen(nummer: int) -> dict[str, float | int | None]:
    return MAIN_MATTEN | {"tackning": 60.0 + nummer, "tackning_alla": 30.0 + nummer}


def _historik(antal: int) -> list[dict[str, Any]]:
    """Historik där täckningen är 60 + n och täckningen med alla nivåer 30 + n i den n:te mergen."""
    return [_rad(nummer, _main_i_mergen(nummer)) for nummer in range(1, antal + 1)]


def _celler(rad: str) -> list[str]:
    return [cell.strip() for cell in rad.strip().strip("|").split("|")]


def _har_cellerna(rad: str, monstren: tuple[str, ...]) -> bool:
    """Raden i tabellen har en cell för varje mönster."""
    celler = _celler(rad)
    return all(
        any(re.fullmatch(rf"{monster}\s*%?", cell) for cell in celler) for monster in monstren
    )


def _tabellens_rader(text: str) -> list[str]:
    return [rad for rad in text.splitlines() if rad.strip().startswith("|")]


def _serierna(text: str) -> list[list[float]]:
    """Talen i varje serie i Mermaid-graferna, som `line [61.0, 62.0]`."""
    traffar = re.findall(r"(?:line|bar)\s*(?:\"[^\"]*\"\s*)?\[([^\]]*)\]", text)
    return [[float(tal) for tal in traff.split(",") if tal.strip()] for traff in traffar]


def _kommentar_med_main() -> str:
    historiken = [_rad(1, MAIN_MATTEN | {"tackning": 80.0}), _rad(2, MAIN_MATTEN)]
    return skript.kommentar(PR_MATTEN, historiken, LANKEN)


def _fran(anvandaren: str | None, identitet: int, text: str | None) -> dict[str, Any]:
    """En kommentar som GitHubs API ger den, med användaren som skrev den."""
    user = None if anvandaren is None else {"login": anvandaren}
    return {"id": identitet, "body": text, "user": user}


@pytest.mark.parametrize("raden", RADERNA_I_TABELLEN, ids=lambda raden: raden[0])
def test_tabellen_har_pr_ens_varde_main_och_skillnaden(
    raden: tuple[str, str, str, str],
) -> None:
    _, *monstren = raden

    rader = _tabellens_rader(_kommentar_med_main())

    assert any(_har_cellerna(rad, tuple(monstren)) for rad in rader), rader


def test_kommentaren_har_tva_trendgrafer_i_mermaid() -> None:
    text = skript.kommentar(PR_MATTEN, _historik(5), LANKEN)

    assert "```mermaid" in text
    assert text.count("xychart-beta") == 2, text


def test_trenden_ar_de_senaste_20_mergarna_och_pr_ens_varde() -> None:
    text = skript.kommentar(PR_MATTEN, _historik(25), LANKEN)

    forvantad = [60.0 + nummer for nummer in range(6, 26)] + [87.4]
    assert forvantad in _serierna(text), _serierna(text)


def test_kommentaren_lankar_till_jobbets_sammanfattning() -> None:
    assert LANKEN in _kommentar_med_main()


def test_kommentaren_har_den_dolda_markoren() -> None:
    assert skript.MARKOR.startswith("<!--")
    assert skript.MARKOR.endswith("-->")
    assert skript.MARKOR in _kommentar_med_main()


def test_kommentaren_med_markoren_uppdateras() -> None:
    kommentarerna = [
        _fran(AGAREN, 11, "Ser bra ut."),
        _fran(CI, 12, _kommentar_med_main()),
        _fran(AGAREN, 13, "Ett svar."),
    ]

    assert skript.kommentar_att_uppdatera(kommentarerna) == 12


def test_en_kopierad_markor_fran_nagon_annan_raknas_inte() -> None:
    """Bara kommentarer från `github-actions[bot]` räknas."""
    kommentarerna = [
        _fran(AGAREN, 11, _kommentar_med_main()),
        _fran(CI, 12, _kommentar_med_main()),
    ]

    assert skript.kommentar_att_uppdatera(kommentarerna) == 12


@pytest.mark.parametrize("anvandaren", [AGAREN, "projektets-agent[bot]", None])
def test_bara_en_kopierad_markor_ger_en_ny_kommentar(anvandaren: str | None) -> None:
    """En användare som är borttagen står som `null` i GitHubs API."""
    kommentarerna = [_fran(anvandaren, 11, _kommentar_med_main())]

    assert skript.kommentar_att_uppdatera(kommentarerna) is None


def test_utan_kommentaren_skrivs_en_ny() -> None:
    kommentarerna = [_fran(CI, 11, "Ser bra ut.")]

    assert skript.kommentar_att_uppdatera(kommentarerna) is None


def _citatet() -> str:
    """En kommentar som citerar hela måttkommentaren, med markören längre ner."""
    citerat = "\n".join(f"> {rad}" for rad in _kommentar_med_main().splitlines())
    return f"Måtten ser rätt ut:\n\n{citerat}\n"


@pytest.mark.parametrize(
    "citatet",
    [_citatet(), f"Markören är `{skript.MARKOR}`.", f"Rubrik\n{skript.MARKOR}\n"],
    ids=["citerad_kommentar", "i_en_mening", "pa_en_egen_rad"],
)
def test_en_kommentar_fran_ci_som_citerar_markoren_raknas_inte(citatet: str) -> None:
    """Agentgranskningen skriver också som `github-actions[bot]` (beslut R8 punkt 6, #55)."""
    fore_den_riktiga = [_fran(CI, 11, citatet), _fran(CI, 12, _kommentar_med_main())]

    assert skript.kommentar_att_uppdatera(fore_den_riktiga) == 12
    assert skript.kommentar_att_uppdatera([_fran(CI, 11, citatet)]) is None


def test_kort_historik_visar_de_mergar_som_finns() -> None:
    """Färre mergar än trendens fönster."""
    text = skript.kommentar(PR_MATTEN, _historik(3), LANKEN)

    assert [61.0, 62.0, 63.0, 87.4] in _serierna(text), _serierna(text)


def test_tom_historik_ger_pr_ens_varden_och_ingen_graf() -> None:
    """kommentaren visar bara PR:ens värden."""
    text = skript.kommentar(PR_MATTEN, [], LANKEN)

    assert "xychart-beta" not in text
    assert "mermaid" not in text
    assert any(_har_cellerna(rad, (r"87[.,]4",)) for rad in _tabellens_rader(text)), text


def test_ett_matt_som_saknas_star_som_saknas_i_tabellen() -> None:
    """Ingen nivå hade data, så täckningen med alla nivåer saknas."""
    matten = PR_MATTEN | {"tackning_alla": None}

    text = skript.kommentar(matten, _historik(2), LANKEN)

    rader = _tabellens_rader(text)
    assert any(_har_cellerna(rad, ("saknas", r"32[.,]0")) for rad in rader), rader


def test_ett_matt_som_saknas_far_det_senaste_kanda_vardet_i_grafen() -> None:
    """Mergen #110 och PR:en saknar täckningen med alla nivåer, så grafen visar
    värdet från #109 för mergen och värdet från #125 för PR:en."""
    historiken = _historik(25)
    historiken[9]["matt"] = historiken[9]["matt"] | {"tackning_alla": None}
    matten = PR_MATTEN | {"tackning_alla": None}

    text = skript.kommentar(matten, historiken, LANKEN)

    forvantad = [30.0 + nummer for nummer in range(6, 26)] + [55.0]
    forvantad[4] = 39.0  # mergen #110, den femte i fönstret
    assert forvantad in _serierna(text), _serierna(text)


def test_ett_matt_som_saknas_i_borjan_far_det_forsta_kanda_vardet() -> None:
    """Täckningen med alla nivåer mättes inte i #101 och #102, så de två första
    punkterna får värdet från #103, det första kända."""
    historiken = _historik(3)
    for raden in historiken[:2]:
        raden["matt"] = raden["matt"] | {"tackning_alla": None}

    text = skript.kommentar(PR_MATTEN, historiken, LANKEN)

    assert [33.0, 33.0, 33.0, 41.2] in _serierna(text), _serierna(text)


def test_ett_matt_som_saknas_i_alla_punkter_visas_inte_som_linje() -> None:
    """Täckningen med alla nivåer har aldrig mätts, så täckningsgrafen har bara
    linjen för grindens täckning, och ingen linje är tom."""
    historiken = [
        _rad(nummer, _main_i_mergen(nummer) | {"tackning_alla": None}) for nummer in range(1, 4)
    ]
    matten = PR_MATTEN | {"tackning_alla": None}

    text = skript.kommentar(matten, historiken, LANKEN)

    serierna = _serierna(text)
    assert [61.0, 62.0, 63.0, 87.4] in serierna, serierna
    assert len(serierna) == ANTAL_LINJER - 1, serierna
    assert all(serierna), serierna


def _graferna_i_mermaid(text: str) -> list[str]:
    """Innehållet i varje block ```mermaid i kommentaren."""
    return re.findall(r"```mermaid\n(.*?)```", text, flags=re.DOTALL)


LINJEN = re.compile(r'^ *line (?:"([^"]*)" )?\[(?:.*, )?([^,\]]+)\]$', re.MULTILINE)


def _linjerna(grafen: str) -> list[tuple[str, float]]:
    """Namnet och den sista punkten för varje linje. En linje utan namn får ett tomt namn."""
    return [(namn, float(sista)) for namn, sista in LINJEN.findall(grafen)]


def test_en_graf_utan_nagot_matt_visas_inte() -> None:
    """Varken grindens täckning eller täckningen med alla nivåer har mätts, så ingen linje i
    täckningsgrafen visas. Kommentaren har då bara arkitekturens graf, och ingen graf utan
    linjer."""
    utan_tackning = {"tackning": None, "tackning_alla": None}
    historiken = [_rad(nummer, MAIN_MATTEN | utan_tackning) for nummer in range(1, 4)]

    text = skript.kommentar(PR_MATTEN | utan_tackning, historiken, LANKEN)

    graferna = _graferna_i_mermaid(text)
    assert len(graferna) == 1, graferna
    assert all(_linjerna(grafen) for grafen in graferna), graferna


# --- Linjernas namn (beslut R8 punkt 6, #55) -------------------------------------------

# Namnen i tabellen i R8, med PR:ens värde för måttet, som är linjens sista punkt.
TACKNINGENS_LINJER = [("Grindens nivåer", 87.4), ("Alla nivåer", 41.2)]
ARKITEKTURENS_LINJER = [
    ("Cykler", 1),
    ("Beroenden", 13),
    ("Par som ändras ihop", 2),
    ("Dubbletter", 7),
]


def test_varje_linje_har_mattets_namn() -> None:
    tackningen, arkitekturen = _graferna_i_mermaid(_kommentar_med_main())

    assert _linjerna(tackningen) == TACKNINGENS_LINJER
    assert _linjerna(arkitekturen) == ARKITEKTURENS_LINJER


def test_raden_under_grafen_har_samma_namn_som_linjerna() -> None:
    raderna = _kommentar_med_main().splitlines()

    assert "Linjerna i ordning: Grindens nivåer; Alla nivåer." in raderna
    assert "Linjerna i ordning: Cykler; Beroenden; Par som ändras ihop; Dubbletter." in raderna


def test_namnen_foljer_mattet_nar_en_linje_saknas() -> None:
    """Den första linjen i varje graf saknas, och de andra behåller sina namn."""
    saknas = {"tackning": None, "cykler": None}
    historiken = [_rad(1, MAIN_MATTEN | saknas)]

    text = skript.kommentar(PR_MATTEN | saknas, historiken, LANKEN)

    tackningen, arkitekturen = _graferna_i_mermaid(text)
    assert _linjerna(tackningen) == TACKNINGENS_LINJER[1:]
    assert _linjerna(arkitekturen) == ARKITEKTURENS_LINJER[1:]
    assert "Linjerna i ordning: Alla nivåer." in text.splitlines()


@pytest.mark.parametrize("graf", list(skript.GRAFERNA))
def test_varje_matt_med_en_graf_har_ett_eget_namn(graf: str) -> None:
    """Gäller också ett mått som läggs till senare."""
    nycklarna = [matt.nyckel for matt in skript.MATTEN if matt.graf == graf]
    matten = dict.fromkeys(nycklarna, 1)

    linjerna = _linjerna("\n".join(skript.grafen(graf, matten, [_rad(1, matten)])))

    namnen = {namn.strip() for namn, _ in linjerna} - {""}
    assert len(namnen) == len(nycklarna), linjerna


def test_historiken_far_en_rad_med_merge_commiten_och_matten(
    tmp_path: Path,
) -> None:
    fil = tmp_path / "historik.json"
    tidigare = _historik(2)
    fil.write_text(json.dumps(tidigare, indent=2), encoding="utf-8")

    skript.lagg_till_i_historiken(
        fil, commit="a" * 40, datum="2026-12-20", pr=150, matten=PR_MATTEN
    )

    historiken = json.loads(fil.read_text(encoding="utf-8"))
    assert historiken[:2] == tidigare
    assert historiken[2] == {
        "commit": "a" * 40,
        "datum": "2026-12-20",
        "pr": 150,
        "matt": PR_MATTEN,
    }


# --- Kommandona, som CI och *Bocka av* kör dem ----------------------------------------


def _skriv_matten(katalog: Path) -> Path:
    fil = katalog / "matt.json"
    fil.write_text(json.dumps(PR_MATTEN), encoding="utf-8")
    return fil


def _kor_kommandot(monkeypatch: pytest.MonkeyPatch, rot: Path, *argument: str | Path) -> None:
    """Kör `scripts/matt.py --rot <rot> <argument>` i testprocessen."""
    argv = ["matt.py", "--rot", str(rot), *(str(arg) for arg in argument)]
    monkeypatch.setattr(sys, "argv", argv)
    skript.main()


def _kor_kommentar_id(kommentarerna: str) -> subprocess.CompletedProcess[str]:
    """Kör `matt.py kommentar-id` som CI, med kommentarerna från `gh api` på stdin."""
    return subprocess.run(
        [sys.executable, str(SKRIPTET), "kommentar-id"],
        input=kommentarerna,
        cwd=ROT,
        capture_output=True,
        text=True,
        check=False,
    )


def _historiken_i(rot: Path) -> Path:
    fil = rot / "docs" / "matt" / "historik.json"
    fil.parent.mkdir(parents=True, exist_ok=True)
    return fil


def test_kommandot_kommentar_jamfor_med_historiken_i_repot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _historiken_i(tmp_path).write_text(json.dumps(_historik(2)), encoding="utf-8")
    matten = _skriv_matten(tmp_path)

    _kor_kommandot(monkeypatch, tmp_path, "kommentar", "--matten", matten, "--lanken", LANKEN)

    text = capsys.readouterr().out
    assert text.startswith(skript.MARKOR), text
    assert LANKEN in text
    rader = _tabellens_rader(text)
    assert any(_har_cellerna(rad, (r"87[.,]4", r"62[.,]0")) for rad in rader), rader


def test_kommandot_kommentar_utan_historiken_visar_bara_pr_ens_varden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`docs/matt/historik.json` finns inte än."""
    matten = _skriv_matten(tmp_path)

    _kor_kommandot(monkeypatch, tmp_path, "kommentar", "--matten", matten, "--lanken", LANKEN)

    text = capsys.readouterr().out
    assert "xychart-beta" not in text
    assert any(_har_cellerna(rad, (r"87[.,]4",)) for rad in _tabellens_rader(text)), text


def test_kommandot_kommentar_id_svarar_med_kommentaren_som_har_markoren() -> None:
    kommentarerna = [
        _fran(CI, 10, None),
        _fran(AGAREN, 11, _kommentar_med_main()),
        _fran(CI, 12, _kommentar_med_main()),
    ]
    rader = "\n".join(json.dumps(kommentaren) for kommentaren in kommentarerna) + "\n\n"

    resultat = _kor_kommentar_id(rader)

    assert resultat.returncode == 0, resultat.stderr
    assert resultat.stdout.strip() == "12"


def test_kommandot_kommentar_id_svarar_tomt_utan_kommentaren() -> None:
    resultat = _kor_kommentar_id(json.dumps(_fran(AGAREN, 11, _kommentar_med_main())) + "\n")

    assert resultat.returncode == 0, resultat.stderr
    assert resultat.stdout.strip() == ""


def test_kommandot_historik_skapar_historiken_med_den_forsta_raden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fil = _historiken_i(tmp_path)
    matten = _skriv_matten(tmp_path)

    _kor_kommandot(
        monkeypatch,
        tmp_path,
        "historik",
        "--matten",
        matten,
        "--commit",
        "b" * 40,
        "--datum",
        "2026-12-20",
        "--pr",
        "151",
    )

    historiken = json.loads(fil.read_text(encoding="utf-8"))
    assert historiken == [
        {"commit": "b" * 40, "datum": "2026-12-20", "pr": 151, "matt": PR_MATTEN},
    ]


@pytest.mark.parametrize("plats", [0, -1], ids=["forsta_raden", "sista_raden"])
def test_historiken_far_ingen_ny_rad_for_en_merge_commit_som_redan_star_dar(
    tmp_path: Path, plats: int
) -> None:
    """Issue #11: *Bocka av* kan köras igen för samma merge."""
    fil = tmp_path / "historik.json"
    tidigare = _historik(2)
    fil.write_text(json.dumps(tidigare, indent=2), encoding="utf-8")

    skript.lagg_till_i_historiken(
        fil, commit=tidigare[plats]["commit"], datum="2026-12-20", pr=150, matten=PR_MATTEN
    )

    assert json.loads(fil.read_text(encoding="utf-8")) == tidigare


def test_kommandot_historik_hoppar_over_en_merge_commit_som_redan_star_dar_och_sager_det(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Issue #11: raden läggs inte till en gång till, och utskriften nämner merge-commiten."""
    fil = _historiken_i(tmp_path)
    tidigare = _historik(2)
    fil.write_text(json.dumps(tidigare, indent=2), encoding="utf-8")
    commit = tidigare[-1]["commit"]

    _kor_kommandot(
        monkeypatch,
        tmp_path,
        "historik",
        "--matten",
        _skriv_matten(tmp_path),
        "--commit",
        commit,
        "--datum",
        "2026-12-20",
        "--pr",
        "102",
    )

    assert json.loads(fil.read_text(encoding="utf-8")) == tidigare
    utskriften = capsys.readouterr()
    assert commit in utskriften.out + utskriften.err, utskriften


def test_kommandot_historik_avslutas_med_noll_nar_merge_commiten_redan_star_dar(
    tmp_path: Path,
) -> None:
    """Issue #11: en ny körning av *Bocka av* för samma merge är inget fel."""
    fil = _historiken_i(tmp_path)
    tidigare = _historik(2)
    fil.write_text(json.dumps(tidigare, indent=2), encoding="utf-8")
    kommandot = [sys.executable, str(SKRIPTET), "--rot", str(tmp_path), "historik"]
    flaggorna = ["--matten", str(_skriv_matten(tmp_path)), "--commit", tidigare[-1]["commit"]]

    resultat = subprocess.run(
        [*kommandot, *flaggorna, "--datum", "2026-12-20", "--pr", "102"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert resultat.returncode == 0, resultat.stderr
    assert json.loads(fil.read_text(encoding="utf-8")) == tidigare


def test_samma_tackning_pa_main_och_i_pr_en_ger_ingen_skillnad() -> None:
    historiken = [_rad(1, MAIN_MATTEN | {"tackning": 87.4})]

    rader = _tabellens_rader(skript.kommentar(PR_MATTEN, historiken, LANKEN))

    assert any(_har_cellerna(rad, (r"87[.,]4", r"±\s*0([.,]0)?")) for rad in rader), rader


def test_ett_matt_som_saknas_pa_main_ger_ingen_skillnad() -> None:
    historiken = [_rad(1, MAIN_MATTEN | {"cykler": None})]

    rader = _tabellens_rader(skript.kommentar(PR_MATTEN, historiken, LANKEN))

    cykler = [rad for rad in rader if "ykler" in rad]
    assert cykler, rader
    assert _celler(cykler[0]).count("saknas") == 2, cykler


@pytest.mark.parametrize("varde", ["87,4", [1], {"x": 1}, True])
def test_matt_som_inte_ar_tal_avvisas(tmp_path: Path, varde: object) -> None:
    """Måtten kommer från PR:ens kod, så kommentaren tar bara emot tal och null."""
    fil = tmp_path / "matt.json"
    fil.write_text(json.dumps(PR_MATTEN | {"cykler": varde}), encoding="utf-8")

    with pytest.raises(SystemExit, match="cykler"):
        skript.las_matten(fil)


def test_okanda_matt_avvisas(tmp_path: Path) -> None:
    fil = tmp_path / "matt.json"
    fil.write_text(json.dumps(PR_MATTEN | {"<script>": 1}), encoding="utf-8")

    with pytest.raises(SystemExit, match="okända"):
        skript.las_matten(fil)


def test_markoren_namnger_inte_projektet() -> None:
    assert "djpiggvar" not in skript.MARKOR
