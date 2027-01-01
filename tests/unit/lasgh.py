"""Ett låtsas-`gh` för proven av skriptet för betrodd text (beslut R9).

`Projektet` bygger ett litet projekt i en tillfällig katalog: repots `scripts/`, en egen
`config/betrodda.toml` och ett eget `agent/projekt.json`. Skriptet körs där från kommandoraden,
med den här filen som `gh` först i PATH. Låtsas-`gh` svarar ur `svar.json` och kan:

- `gh api <ändpunkt>` för läsning, med `--paginate`, `--slurp` och `-H`. Utan `--paginate` ges
  bara första sidan, eller sidan i `?page=`. En ändpunkt utan svar ger 404, som hos GitHub.
- `gh project item-list <nummer> --owner <ägare> --format json`, med högst 30 kort utan
  `--limit`, som i det riktiga kommandot.
- `gh pr comment <nummer>` med `--body` eller `--body-file`. Kommentaren sparas bredvid
  `svar.json`, där `kommentarerna` läser den. En text som är längre än `LANGSTA_KOMMENTAREN`
  avvisas, som hos GitHub.
- `gh api --method POST repos/<ägare>/<repo>/pulls/<nummer>/comments --input -`, med
  radkommentaren som JSON på standard in. `radkommentarerna` läser dem som togs emot. En rad i
  `avvisade_rader` i svaren ger 422, som en rad som inte finns i diffen hos GitHub.
- `gh pr edit <nummer> --remove-label <etikett>`. `borttagna_etiketter` läser vad som togs bort.

Argumenten i varje anrop sparas bredvid `svar.json`, där `anropen` läser dem.

Med `BARA_LASNING` i svaren får token bara läsa, som för en PR från en fork. Då misslyckas
kommandona som skriver. Med `INGEN_KOMMENTAR` misslyckas bara `gh pr comment`. Med
`UTAN_KONTAKT` når `gh` inte GitHub, så felet har ingen statuskod. Med `SOM_I_CI`
kräver varje kommando `GH_TOKEN`, och `gh pr` och platshållarna i `gh api` kräver ett repo.

Allt annat nekas, också GraphQL, som är stängt i en autonom session (docs/autonomt.md).
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

ROT = Path(__file__).resolve().parents[2]
SKRIPTET = "scripts/betrodd_text.py"
REPOT = "Exempel/projektet"
BOARDENS_AGARE = "Exempel"
BOARDENS_NUMMER = 7

AGAREN = "agaren"
APPEN = "projektet-agent[bot]"
CI = "github-actions[bot]"
DEPENDABOT = "dependabot[bot]"
VERKTYGSBOTEN = "prov-verktyg[bot]"
ANNAN = "nagon-annan"

MATTENS_MARKOR = "<!-- prov-matt -->"
GRANSKNINGENS_MARKOR = "## Agentgranskning"

BOARDEN = f'agare = "{BOARDENS_AGARE}"\nnummer = {BOARDENS_NUMMER}\n'
VERKTYGSBOTARNA = f'verktygsbotar = ["{VERKTYGSBOTEN}"]\n'
LISTAN = f"""\
avsandare = ["{AGAREN}", "{APPEN}"]
med_markor = ["{CI}"]
markorer = ["{MATTENS_MARKOR}", "{GRANSKNINGENS_MARKOR}"]
{VERKTYGSBOTARNA}
[boarden]
"""


# --- Svaren ------------------------------------------------------------------------


def objekt(varde: dict[str, Any]) -> dict[str, Any]:
    return {"objekt": varde}


def sidor(*sidorna: list[dict[str, Any]]) -> dict[str, Any]:
    return {"sidor": list(sidorna)}


def fel(status: int) -> dict[str, Any]:
    return {"fel": status}


KOMMENTARERNA = "kommentarer.jsonl"
ETIKETTERNA = "etiketter.jsonl"
ANROPEN = "anrop.jsonl"
RADKOMMENTARERNA = "radkommentarer.jsonl"
BARA_LASNING = {"bara_lasning": True}
INGEN_KOMMENTAR = {"ingen_kommentar": True}
UTAN_KONTAKT = {"utan_kontakt": True}
SOM_I_CI = {"som_i_ci": True}
LANGSTA_KOMMENTAREN = 65_536


def kommentarerna(katalog: Path) -> list[dict[str, str]]:
    """Kommentarerna som har skrivits med `gh pr comment`, med PR:ens nummer och texten."""
    return _sparade(katalog / KOMMENTARERNA)


def radkommentarerna(katalog: Path) -> list[dict[str, Any]]:
    """Radkommentarerna som GitHub har tagit emot: PR:ens nummer och fälten i anropet."""
    return _sparade(katalog / RADKOMMENTARERNA)


def borttagna_etiketter(katalog: Path) -> list[dict[str, str]]:
    """Etiketterna som har tagits bort med `gh pr edit`, med PR:ens nummer."""
    return _sparade(katalog / ETIKETTERNA)


def anropen(katalog: Path) -> list[str]:
    """Argumenten i varje anrop, en rad per anrop."""
    return [anropet["argumenten"] for anropet in _sparade(katalog / ANROPEN)]


def _sparade(fil: Path) -> list[dict[str, Any]]:
    if not fil.exists():
        return []
    return [json.loads(rad) for rad in fil.read_text(encoding="utf-8").splitlines()]


# --- Projektet där skriptet körs ------------------------------------------------------


def skriv_gh(katalog: Path) -> Path:
    """Skriver låtsas-`gh` i katalogen. Proven delar en, eftersom macOS prövar varje ny körbar
    fil första gången den körs, vilket tar längre tid än själva provet."""
    gh = katalog / "gh"
    kallan = Path(__file__).read_text(encoding="utf-8")
    gh.write_text(f"#!{sys.executable} -IS\n{kallan}", encoding="utf-8")
    gh.chmod(0o755)
    return katalog


class Projektet:
    def __init__(self, katalog: Path, gh_katalogen: Path, boarden: str = BOARDEN) -> None:
        self.katalog = katalog
        self.gh_katalogen = gh_katalogen
        self.svaren: dict[str, Any] = {"api": {}, "kort": []}
        shutil.copytree(
            ROT / "scripts", katalog / "scripts", ignore=shutil.ignore_patterns("__pycache__")
        )
        self._skriv("config/betrodda.toml", LISTAN + boarden)
        self._skriv("agent/projekt.json", json.dumps({"namn": "projektet", "repo": REPOT}))

    def _skriv(self, namn: str, text: str) -> None:
        fil = self.katalog / namn
        fil.parent.mkdir(exist_ok=True)
        fil.write_text(text, encoding="utf-8")

    def svara(self, andpunkt: str, svaret: dict[str, Any]) -> None:
        """Svaret för en ändpunkt under `repos/<ägare>/<repo>/`."""
        self.svaren["api"][andpunkt] = svaret

    def kor(self, *argument: str) -> subprocess.CompletedProcess[str]:
        # Utan kontrollen ser ett skript som saknas ut som ett väntat fel från skriptet.
        assert (self.katalog / SKRIPTET).exists(), f"{SKRIPTET} finns inte"
        self._skriv("svar.json", json.dumps(self.svaren))
        miljon = {
            **os.environ,
            "PATH": f"{self.gh_katalogen}{os.pathsep}{os.environ['PATH']}",
            "LASGH_SVAR": str(self.katalog / "svar.json"),
        }
        return subprocess.run(
            (sys.executable, SKRIPTET, *argument),
            cwd=self.katalog,
            env=miljon,
            capture_output=True,
            text=True,
            check=False,
        )


# --- Kommandot `gh` -------------------------------------------------------------------


def _avsluta(meddelandet: str, kod: int = 1) -> int:
    print(f"gh: {meddelandet}", file=sys.stderr)
    return kod


def _dela(argument: list[str], med_varde: set[str]) -> tuple[list[str], dict[str, str]]:
    """Orden utan flagga, och flaggorna med sina värden (tomt för en flagga utan värde)."""
    orden: list[str] = []
    flaggorna: dict[str, str] = {}
    resten = iter(argument)
    for ordet in resten:
        namnet, _, vardet = ordet.partition("=")
        if not ordet.startswith("-"):
            orden.append(ordet)
        elif namnet in med_varde:
            flaggorna[namnet] = vardet or next(resten)
        else:
            flaggorna[ordet] = ""
    return orden, flaggorna


def _pa_status(poster: list[dict[str, Any]], fragan: dict[str, list[str]]) -> list[dict[str, Any]]:
    """Listan med issues och PR:er har bara de öppna, om inte `state` säger något annat."""
    status = fragan.get("state", ["open"])[0]
    return [post for post in poster if status in ("all", post["state"])]


def _sidorna(andpunkt: str, fragan: dict[str, list[str]], svaret: dict[str, Any]) -> list[Any]:
    if andpunkt not in ("issues", "pulls"):
        return svaret["sidor"]
    return [_pa_status(sidan, fragan) for sidan in svaret["sidor"]]


def _det_som_skrivs(
    sidorna: list[Any], flaggorna: dict[str, str], fragan: dict[str, list[str]]
) -> Any:
    if "--slurp" in flaggorna:
        return sidorna
    if "--paginate" in flaggorna:
        return [post for sidan in sidorna for post in sidan]
    plats = int(fragan.get("page", ["1"])[0]) - 1
    return sidorna[plats] if plats < len(sidorna) else []


def _svara_med_fel(status: int) -> int:
    print(json.dumps({"message": "Not Found" if status == 404 else "Fel", "status": str(status)}))
    return _avsluta(f"Fel från GitHub (HTTP {status})")


def _avvisas(kommentaren: dict[str, Any], svaren: dict[str, Any]) -> bool:
    """Om GitHub svarar 422: ett fält saknas, raden är inte ett tal eller finns inte i diffen,
    eller texten är för lång."""
    if {"body", "path", "line", "commit_id"} - set(kommentaren):
        return True
    raden = kommentaren["line"]
    for_lang = len(kommentaren["body"]) > LANGSTA_KOMMENTAREN
    return type(raden) is not int or for_lang or raden in svaren.get("avvisade_rader", [])


def _radkommentarens_pr(argument: list[str]) -> str:
    """PR:ens nummer i adressen, eller tomt om anropet inte skapar en radkommentar."""
    orden, flaggorna = _dela(argument, {"-X", "--method", "--input", "-H", "--header"})
    metoden = flaggorna.get("--method") or flaggorna.get("-X")
    adressen = re.fullmatch(r"/?repos/[^/]+/[^/]+/pulls/(\d+)/comments", orden[0])
    ratt_form = (metoden, flaggorna["--input"]) == ("POST", "-")
    return adressen[1] if ratt_form and adressen else ""


def _radkommentera(argument: list[str], svaren: dict[str, Any]) -> int:
    pr = _radkommentarens_pr(argument)
    if not pr:
        return _avsluta(f"låtsas-gh kan inte: api {argument}", 2)
    if svaren.get("bara_lasning"):
        return _svara_med_fel(403)
    kommentaren = json.load(sys.stdin)
    if _avvisas(kommentaren, svaren):
        return _svara_med_fel(422)
    if "--silent" not in argument:
        print(json.dumps(kommentaren))
    return _spara(RADKOMMENTARERNA, {"pr": pr, **kommentaren})


def _api(argument: list[str], svaren: dict[str, Any]) -> int:
    if "--input" in argument:
        return _radkommentera(argument, svaren)
    orden, flaggorna = _dela(argument, {"-H", "--header", "-X", "--method"})
    okanda = set(flaggorna) - {"--paginate", "--slurp", "-H", "--header"}
    adressen = re.fullmatch(r"/?repos/[^/]+/[^/?]+/?([^?]*)\??(.*)", orden[0])
    if okanda or adressen is None:
        return _avsluta(f"låtsas-gh kan inte: api {argument}", 2)
    if "--slurp" in flaggorna and "--paginate" not in flaggorna:
        return _avsluta("`--paginate` krävs med `--slurp`")
    andpunkt, fragan = adressen[1], parse_qs(adressen[2])
    svaret = svaren["api"].get(andpunkt, fel(404))
    if "fel" in svaret:
        return _svara_med_fel(svaret["fel"])
    if "objekt" in svaret:
        print(json.dumps(svaret["objekt"]))
        return 0
    print(json.dumps(_det_som_skrivs(_sidorna(andpunkt, fragan, svaret), flaggorna, fragan)))
    return 0


def _boarden(argument: list[str], svaren: dict[str, Any]) -> int:
    orden, flaggorna = _dela(argument, {"--owner", "--limit", "-L", "--format"})
    if orden != [str(BOARDENS_NUMMER)] or flaggorna.get("--owner") != BOARDENS_AGARE:
        return _avsluta(f"boarden finns inte: {argument}")
    if flaggorna.get("--format") != "json":
        return _avsluta("låtsas-gh kan bara --format json", 2)
    gransen = int(flaggorna.get("--limit") or flaggorna.get("-L") or 30)
    korten = svaren["kort"]
    print(json.dumps({"items": korten[:gransen], "totalCount": len(korten)}))
    return 0


def _kommentarens_text(flaggorna: dict[str, str]) -> str:
    filen = flaggorna.get("--body-file") or flaggorna.get("-F")
    if filen is None:
        return flaggorna.get("--body") or flaggorna["-b"]
    return sys.stdin.read() if filen == "-" else Path(filen).read_text(encoding="utf-8")


def _spara(namnet: str, posten: dict[str, Any]) -> int:
    """Lägger till det som skrevs i en fil bredvid `svar.json`."""
    with Path(os.environ["LASGH_SVAR"]).with_name(namnet).open("a", encoding="utf-8") as filen:
        filen.write(f"{json.dumps(posten)}\n")
    return 0


def _kommentera(argument: list[str]) -> int:
    med_varde = {"--body", "-b", "--body-file", "-F", "--repo", "-R"}
    orden, flaggorna = _dela(argument, med_varde)
    texten = _kommentarens_text(flaggorna)
    if len(texten) > LANGSTA_KOMMENTAREN:
        return _avsluta("Body is too long (maximum is 65536 characters)")
    return _spara(KOMMENTARERNA, {"pr": orden[0], "text": texten})


def _ta_bort_etiketten(argument: list[str]) -> int:
    orden, flaggorna = _dela(argument, {"--remove-label", "--repo", "-R"})
    if set(flaggorna) - {"--repo", "-R"} != {"--remove-label"}:
        return _avsluta(f"låtsas-gh kan inte: pr edit {argument}", 2)
    return _spara(ETIKETTERNA, {"pr": orden[0], "etiketten": flaggorna["--remove-label"]})


SKRIVNINGARNA = {"comment": _kommentera, "edit": _ta_bort_etiketten}


def _skriv_i_pren(argument: list[str], svaren: dict[str, Any]) -> int:
    if svaren.get("bara_lasning"):
        return _avsluta("Resource not accessible by integration (HTTP 403)")
    if svaren.get("ingen_kommentar") and argument[0] == "comment":
        return _avsluta("Fel från GitHub (HTTP 502)")
    return SKRIVNINGARNA[argument[0]](argument[1:])


def _det_som_saknas(argument: list[str]) -> str:
    """Det `gh` behöver i CI, där ingen är inloggad och jobbet kan sakna PR:ens utcheckning."""
    if not os.environ.get("GH_TOKEN"):
        return "GH_TOKEN"
    har_repot = bool(os.environ.get("GH_REPO")) or bool({"--repo", "-R"} & set(argument))
    behover_repot = argument[0] == "pr" or "{owner}" in " ".join(argument)
    return "GH_REPO" if behover_repot and not har_repot else ""


def main(argument: list[str]) -> int:
    svaren = json.loads(Path(os.environ["LASGH_SVAR"]).read_text(encoding="utf-8"))
    _spara(ANROPEN, {"argumenten": " ".join(argument)})
    if svaren.get("som_i_ci") and (saknas := _det_som_saknas(argument)):
        return _avsluta(f"{saknas} saknas", 4)
    if svaren.get("utan_kontakt"):
        return _avsluta("error connecting to api.github.com")
    if argument[:1] == ["api"]:
        return _api(argument[1:], svaren)
    if argument[:2] == ["project", "item-list"]:
        return _boarden(argument[2:], svaren)
    if argument[:2] in (["pr", "comment"], ["pr", "edit"]):
        return _skriv_i_pren(argument[1:], svaren)
    return _avsluta(f"låtsas-gh kan inte: {argument}", 2)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
