"""Projektets inställningar för sandlådan, i `agent/projekt.json`.

Allt som skiljer ett projekt från ett annat står i filen: namnet, repot, GitHub-appen, projektets
egna skyddade filer och kataloger, nätverksvärdarna för språkets paket och nonos basprofil.
Filen ligger i `agent/`, som en session inte får skriva i, och läses från klonen av `main`.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import agentprojekt as skript

ROT = Path(__file__).resolve().parents[2]

FULLSTANDIG = {
    "namn": "musiksorterare",
    "repo": "Zappiamo-AB/musiksorterare",
    "app": {
        "namn": "musiksorterare-agent",
        "app_id": "111",
        "installation_id": "222",
        "anvandar_id": "333",
    },
    "skyddat": {"filer": ["go.mod", "go.sum"], "kataloger": ["infra"]},
    "natverk": {"vardar": ["proxy.golang.org", "sum.golang.org"]},
    "nono": {"bas": "go-dev", "grupper": []},
}


def _fil(tmp_path: Path, innehall: object) -> Path:
    fil = tmp_path / "projekt.json"
    fil.write_text(json.dumps(innehall), encoding="utf-8")
    return fil


def test_alla_falt_lases(tmp_path: Path) -> None:
    projekt = skript.las(_fil(tmp_path, FULLSTANDIG))
    assert projekt.namn == "musiksorterare"
    assert projekt.repo == "Zappiamo-AB/musiksorterare"
    assert projekt.repo_namn == "musiksorterare"
    assert projekt.app_namn == "musiksorterare-agent"
    assert (projekt.app_id, projekt.installation_id, projekt.anvandar_id) == ("111", "222", "333")
    assert projekt.skyddade_filer == ("go.mod", "go.sum")
    assert projekt.skyddade_kataloger == ("infra",)
    assert projekt.vardar == ("proxy.golang.org", "sum.golang.org")
    assert (projekt.nono_bas, projekt.nono_grupper) == ("go-dev", ())


def test_bara_namn_och_repo_kravs(tmp_path: Path) -> None:
    projekt = skript.las(_fil(tmp_path, {"namn": "projekt", "repo": "Zappiamo-AB/projekt"}))
    assert projekt.app_namn == ""
    assert projekt.skyddade_filer == ()
    assert projekt.skyddade_kataloger == ()
    assert projekt.vardar == ()
    assert projekt.nono_bas == "python-dev"


@pytest.mark.parametrize(
    ("innehall", "faltet"),
    [
        ({"repo": "Zappiamo-AB/projekt"}, "namn"),
        ({"namn": "Mitt Projekt", "repo": "Zappiamo-AB/projekt"}, "namn"),
        ({"namn": "../projekt", "repo": "Zappiamo-AB/projekt"}, "namn"),
        ({"namn": "projekt"}, "repo"),
        ({"namn": "projekt", "repo": "projekt"}, "repo"),
        (
            {"namn": "projekt", "repo": "Zappiamo-AB/projekt", "skyddat": {"filer": "go.mod"}},
            "filer",
        ),
        ({"namn": "projekt", "repo": "Zappiamo-AB/projekt", "app": {"app_id": 111}}, "app_id"),
        (["namn", "projekt"], "projekt.json"),
    ],
)
def test_en_felaktig_installning_namnger_faltet(
    tmp_path: Path, innehall: object, faltet: str
) -> None:
    with pytest.raises(skript.Projektfel, match=faltet):
        skript.las(_fil(tmp_path, innehall))


def test_en_fil_som_saknas_eller_inte_ar_json_ger_ett_tydligt_fel(tmp_path: Path) -> None:
    with pytest.raises(skript.Projektfel, match="projekt.json"):
        skript.las(tmp_path / "projekt.json")
    trasig = tmp_path / "trasig.json"
    trasig.write_text("{", encoding="utf-8")
    with pytest.raises(skript.Projektfel, match="trasig.json"):
        skript.las(trasig)


def test_git_identiteten_ar_appens(tmp_path: Path) -> None:
    projekt = skript.las(_fil(tmp_path, FULLSTANDIG))
    assert skript.gitanvandare(projekt) == (
        "[user]\n"
        "\tname = musiksorterare-agent[bot]\n"
        "\temail = 333+musiksorterare-agent[bot]@users.noreply.github.com\n"
    )


def test_git_identiteten_kraver_appen(tmp_path: Path) -> None:
    projekt = skript.las(_fil(tmp_path, {"namn": "projekt", "repo": "Zappiamo-AB/projekt"}))
    with pytest.raises(skript.Projektfel, match="anvandar_id"):
        skript.gitanvandare(projekt)


def test_mallens_installning_gar_att_lasa() -> None:
    projekt = skript.las(skript.STANDARDFIL)
    assert skript.STANDARDFIL == ROT / "agent" / "projekt.json"
    assert projekt.namn
    assert "/" in projekt.repo


def _kor(*argument: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROT / "scripts" / "agentprojekt.py"), *argument],
        capture_output=True,
        text=True,
        check=False,
    )


def test_skalet_far_ett_falt_ur_installningen(tmp_path: Path) -> None:
    fil = _fil(tmp_path, FULLSTANDIG)
    assert _kor("--fil", str(fil), "falt", "namn").stdout == "musiksorterare\n"
    assert _kor("--fil", str(fil), "falt", "repo").stdout == "Zappiamo-AB/musiksorterare\n"


def test_skalet_far_git_identiteten(tmp_path: Path) -> None:
    utskrift = _kor("--fil", str(_fil(tmp_path, FULLSTANDIG)), "gitanvandare").stdout
    assert utskrift.startswith("[user]\n\tname = musiksorterare-agent[bot]\n")


def test_ett_okant_falt_eller_en_felaktig_fil_ger_slutkod_1(tmp_path: Path) -> None:
    fil = _fil(tmp_path, FULLSTANDIG)
    okant = _kor("--fil", str(fil), "falt", "losenord")
    assert okant.returncode == 1
    assert "losenord" in okant.stderr
    saknas = _kor("--fil", str(tmp_path / "saknas.json"), "falt", "namn")
    assert saknas.returncode == 1
    assert "saknas.json" in saknas.stderr
