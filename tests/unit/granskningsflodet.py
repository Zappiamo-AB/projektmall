"""Kör jobben i `.github/workflows/agentgranskning.yml` på låtsas, för proven av R9 punkt 7.

`kor_laget` kör jobben i filens ordning. Jobbets `if` räknas ut med resultatet och utdata från
jobben i `needs`, och varje jobb får en egen tom arbetskatalog och en token med jobbets
rättigheter. Stegen körs i ordning som GitHub gör: villkoret i `if` räknas ut, `run` körs på
riktigt med bash, och svarskoden, `GITHUB_OUTPUT` och `GITHUB_ENV` avgör resten av stegen. `gh` är
`lasgh.py`. Undantagen är:

- `actions/checkout` kopierar in katalogen `pr`, eller länkar in `main` som `main-skript/`.
  Utcheckningen av PR:en tar bort länken igen, som `git clean` i den riktiga gör.
- Steget med `anthropics/claude-code-action` körs inte. `granskad` säger om det skulle ha körts.
  `Laget` avgör om det lyckas, vilken fil det lämnar som `execution_file` och svaret, som står i
  filens slutmeddelande och i utdatan `structured_output`. Svaret lämnas bara när granskaren har
  fått `--json-schema`.
- Steget `isolering` kräver sudo och körs inte. `Laget` avgör om det lyckas.

Före varje steg skrivs stegets `env` och `with` i loggen, som runnern gör. Runnern skriver också
kommandona i `run`. De är inte med här.

Arbetsflödets delar läses med `arbetsflodet.py`.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from arbetsflodet import ACTIONEN, UTCHECKNINGEN, flodet, jobbets_delar, rattigheterna
from lasgh import (
    AGAREN,
    APPEN,
    BARA_LASNING,
    REPOT,
    SOM_I_CI,
    borttagna_etiketter,
    kommentarerna,
    radkommentarerna,
)

MAIN_SKRIPT = "main-skript"

INLOGGNINGEN = "secrets.CLAUDE_CODE_OAUTH_TOKEN"
PRENS_REPO = "github.event.pull_request.head.repo.full_name"
FORKEN = "nagon-annan/projektet"
COMMITEN = "0123456789abcdef0123456789abcdef01234567"
SVARET = json.dumps({"sammanfattning": "Inga fynd.", "radkommentarer": []})

# Händelsen: PR 21 blir klar för granskning, och inloggningen till Claude finns.
HANDELSEN: dict[str, Any] = {
    "github.token": "prov-token",
    "github.repository": REPOT,
    "github.event.action": "ready_for_review",
    "github.event.number": "21",
    "github.event.pull_request.number": "21",
    "github.event.pull_request.head.sha": COMMITEN,
    "github.event.pull_request.user.login": AGAREN,
    PRENS_REPO: REPOT,
    INLOGGNINGEN: "prov-inloggning",
    "secrets.GITHUB_TOKEN": "prov-token",
    "vars.AGENT_APP": APPEN.removesuffix("[bot]"),
}

ORDEN = re.compile(r"'[^']*'|[\w.-]+|&&|\|\||[!=]=|[!(),]")
OPERATORERNA = {"&&": " and ", "||": " or ", "!": " not ", "true": "True", "false": "False"}
STATUSFUNKTIONERNA = ("always", "success", "failure", "cancelled")


# --- Läget i jobbet och uttrycken -----------------------------------------------------


def _som_text(varde: object) -> str:
    return str(varde).lower() if isinstance(varde, bool) else str(varde)


@dataclass(frozen=True)
class Laget:
    """Det som skiljer körningarna åt.

    Utan `har_inloggning` saknas hemligheten, som för en PR från en fork eller Dependabot.
    `fran_fork` ger PR:en en gren i ett annat repo och en token som bara får läsa. `etiketten`
    gör händelsen till `labeled`. `svaret` är granskarens svar enligt JSON-schemat, och är
    det tomt lämnas inget svar. `utskriften` ersätter innehållet i filen som granskaren lämnar, och
    är den tom lämnas ingen fil.
    `fran_appen` ger PR:en projektets app som författare."""

    har_inloggning: bool = True
    fran_fork: bool = False
    fran_appen: bool = False
    isoleringen_lyckas: bool = True
    utkast: bool = False
    etiketten: str = ""
    utskriften: str | None = None
    svaret: str = SVARET
    granskaren_lyckas: bool = True

    def namnen(self) -> dict[str, Any]:
        namnen = HANDELSEN | {"github.event.pull_request.draft": self.utkast}
        if not self.har_inloggning:
            del namnen[INLOGGNINGEN]
        if self.fran_fork:
            namnen[PRENS_REPO] = FORKEN
        if self.fran_appen:
            namnen["github.event.pull_request.user.login"] = APPEN
        if self.etiketten:
            namnen |= {"github.event.action": "labeled", "github.event.label.name": self.etiketten}
        return namnen


@dataclass
class Jobbet:
    """Läget i ett jobb. Ett namn som saknas i `namnen` är tomt, som hos GitHub. `rot` är
    provets katalog, med `pr`, `main` och `svar.json`."""

    namnet: str
    rot: Path
    gh: Path
    laget: Laget
    namnen: dict[str, Any]
    miljon: dict[str, str] = field(default_factory=dict)
    misslyckat: bool = False
    granskad: bool = False
    loggen: str = ""

    @property
    def katalogen(self) -> Path:
        """Jobbets arbetskatalog. Den är tom tills något checkas ut."""
        return self.rot / "arbete" / self.namnet

    def _oversatt(self, ordet: str) -> str:
        """Ett ord i GitHubs uttryck som Python. Tal jämförs som text."""
        if ordet in OPERATORERNA:
            return OPERATORERNA[ordet]
        if ordet[0] in "'!=()," or ordet in (*STATUSFUNKTIONERNA, "format"):
            return ordet
        return repr(ordet if ordet.isdigit() else self.namnen.get(ordet, ""))

    def rakna(self, uttrycket: str) -> Any:
        funktionerna = {
            "always": lambda: True,
            "success": lambda: not self.misslyckat,
            "failure": lambda: self.misslyckat,
            "cancelled": lambda: False,
            "format": lambda mallen, *varden: mallen.format(*varden),
        }
        som_python = "".join(self._oversatt(ordet) for ordet in ORDEN.findall(uttrycket))
        return eval(som_python.strip(), funktionerna)

    def fyll_i(self, texten: object) -> str:
        """Texten med värdet av varje `${{ … }}`."""
        return re.sub(
            r"\$\{\{(.*?)\}\}", lambda traff: _som_text(self.rakna(traff[1])), _som_text(texten)
        )

    def ska_koras(self, delen: dict[str, Any]) -> bool:
        """Om steget, eller jobbet självt, ska köras. Utan en statusfunktion i villkoret krävs
        att inget tidigare har fallit."""
        villkoret = str(delen.get("if", "success()"))
        har_status = any(f"{namn}()" in villkoret for namn in STATUSFUNKTIONERNA)
        if self.misslyckat and not har_status:
            return False
        return bool(self.rakna(villkoret.replace("${{", "").replace("}}", "")))

    def satt_miljon(self, varden: dict[str, Any]) -> None:
        for namn, varde in varden.items():
            self.miljon[namn] = self.namnen[f"env.{namn}"] = self.fyll_i(varde)


@dataclass
class Korningen:
    """Hela körningen. `jobben` är de som startade, och `resultaten` har alla jobb."""

    rot: Path
    jobben: dict[str, Jobbet] = field(default_factory=dict)
    resultaten: dict[str, str] = field(default_factory=dict)
    utdata: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def loggen(self) -> str:
        return "".join(jobbet.loggen for jobbet in self.jobben.values())

    @property
    def misslyckat(self) -> bool:
        """Om något jobb är rött."""
        return "failure" in self.resultaten.values()

    @property
    def granskad(self) -> bool:
        return any(jobbet.granskad for jobbet in self.jobben.values())

    @property
    def kommentarerna(self) -> list[dict[str, str]]:
        return kommentarerna(self.rot)

    @property
    def radkommentarerna(self) -> list[dict[str, Any]]:
        return radkommentarerna(self.rot)

    @property
    def borttagna_etiketter(self) -> list[dict[str, str]]:
        return borttagna_etiketter(self.rot)

    def namnen_fran(self, behovda: list[str]) -> dict[str, str]:
        """`needs.<jobb>.result` och `needs.<jobb>.outputs.<namn>`."""
        resultaten = {f"needs.{jobb}.result": self.resultaten[jobb] for jobb in behovda}
        utdata = {
            f"needs.{jobb}.outputs.{namn}": varde
            for jobb in behovda
            for namn, varde in self.utdata[jobb].items()
        }
        return resultaten | utdata


# --- Stegen ---------------------------------------------------------------------------


def _las_utdata(fil: Path) -> dict[str, str]:
    """`namn=värde` och `namn<<SLUT`, som i `GITHUB_OUTPUT` och `GITHUB_ENV`. Filen töms."""
    texten = fil.read_text(encoding="utf-8")
    fil.write_text("", encoding="utf-8")
    flera_rader = re.compile(r"^([\w-]+)<<(.+)\n([\s\S]*?)\n?^\2$", re.MULTILINE)
    varden = {traff[1]: traff[3] for traff in flera_rader.finditer(texten)}
    return varden | dict(re.findall(r"^([\w-]+)=(.*)$", flera_rader.sub("", texten), re.M))


def _filerna(jobbet: Jobbet) -> dict[str, Path]:
    namnen = ("GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_STEP_SUMMARY")
    filerna = {namn: jobbet.rot / namn for namn in namnen}
    for fil in filerna.values():
        fil.touch()
    return filerna


def _utan_inloggningen() -> dict[str, str]:
    """Miljön utan det som `gh` annars kan läsa från den som kör proven."""
    egna = ("GH_TOKEN", "GITHUB_TOKEN", "GH_REPO")
    return {namn: varde for namn, varde in os.environ.items() if namn not in egna}


def _stegets_miljo(
    jobbet: Jobbet, steget: dict[str, Any], filerna: dict[str, Path]
) -> dict[str, str]:
    sokvagen = (jobbet.gh, Path(sys.executable).parent, os.environ["PATH"])
    return {
        **_utan_inloggningen(),
        **jobbet.miljon,
        **{namn: jobbet.fyll_i(varde) for namn, varde in steget.get("env", {}).items()},
        **{namn: str(fil) for namn, fil in filerna.items()},
        "PATH": os.pathsep.join(map(str, sokvagen)),
        "LASGH_SVAR": str(jobbet.rot / "svar.json"),
        "GITHUB_REPOSITORY": REPOT,
        "GITHUB_WORKSPACE": str(jobbet.katalogen),
        "RUNNER_TEMP": str(jobbet.rot),
    }


def _kor_skalet(jobbet: Jobbet, steget: dict[str, Any]) -> bool:
    filerna = _filerna(jobbet)
    korningen = subprocess.run(
        ("bash", "-e", "-c", jobbet.fyll_i(steget["run"])),
        cwd=jobbet.katalogen,
        env=_stegets_miljo(jobbet, steget, filerna),
        capture_output=True,
        text=True,
        check=False,
    )
    jobbet.loggen += korningen.stdout + korningen.stderr
    for namn, varde in _las_utdata(filerna["GITHUB_OUTPUT"]).items():
        jobbet.namnen[f"steps.{steget.get('id')}.outputs.{namn}"] = varde
    jobbet.satt_miljon(_las_utdata(filerna["GITHUB_ENV"]))
    return korningen.returncode == 0


def _checka_ut(jobbet: Jobbet, installningarna: dict[str, Any]) -> None:
    kallan = jobbet.rot / ("main" if installningarna.get("ref") == "main" else "pr")
    if "path" in installningarna:
        malet = jobbet.katalogen / installningarna["path"]
        malet.symlink_to(kallan, target_is_directory=True)
        return
    (jobbet.katalogen / MAIN_SKRIPT).unlink(missing_ok=True)
    shutil.copytree(kallan, jobbet.katalogen, dirs_exist_ok=True)


def _utskriften(laget: Laget, svaret: str) -> str:
    """Innehållet i `execution_file`, med svaret i slutmeddelandet."""
    if laget.utskriften is not None:
        return laget.utskriften
    slutet: dict[str, Any] = {"type": "result", "permission_denials": []}
    if svaret:
        slutet["structured_output"] = json.loads(svaret)
    return json.dumps([slutet])


def _granska(jobbet: Jobbet, steget: dict[str, Any]) -> bool:
    """Filen ligger i runnerns tillfälliga katalog, också när granskaren misslyckas."""
    jobbet.granskad = True
    utdata = f"steps.{steget.get('id')}.outputs"
    har_schemat = "--json-schema" in shlex.split(steget["with"]["claude_args"])
    svaret = jobbet.laget.svaret if har_schemat else ""
    utskriften = _utskriften(jobbet.laget, svaret)
    jobbet.namnen[f"{utdata}.structured_output"] = svaret
    if utskriften:
        filen = jobbet.rot / "claude-execution-output.json"
        filen.write_text(utskriften, encoding="utf-8")
        jobbet.namnen[f"{utdata}.execution_file"] = str(filen)
    return jobbet.laget.granskaren_lyckas


def _utfor(jobbet: Jobbet, steget: dict[str, Any]) -> bool:
    """Om steget lyckades."""
    if steget.get("id") == "isolering":
        return jobbet.laget.isoleringen_lyckas
    if "run" in steget:
        return _kor_skalet(jobbet, steget)
    if steget["uses"].startswith(ACTIONEN):
        return _granska(jobbet, steget)
    if steget["uses"].startswith(UTCHECKNINGEN):
        _checka_ut(jobbet, steget.get("with", {}))
    return True


def _logga_indata(jobbet: Jobbet, steget: dict[str, Any]) -> None:
    """Stegets `env`, med jobbets, och `with`, som runnern skriver dem före steget."""
    egna = {**steget.get("env", {}), **steget.get("with", {})}
    varden = jobbet.miljon | {namn: jobbet.fyll_i(varde) for namn, varde in egna.items()}
    jobbet.loggen += "".join(f"  {namn}: {varde}\n" for namn, varde in varden.items())


def _kor_steget(jobbet: Jobbet, steget: dict[str, Any]) -> None:
    _logga_indata(jobbet, steget)
    lyckades = _utfor(jobbet, steget)
    jobbet.namnen[f"steps.{steget.get('id')}.outcome"] = "success" if lyckades else "failure"
    if not lyckades and not steget.get("continue-on-error"):
        jobbet.misslyckat = True


# --- Jobben ---------------------------------------------------------------------------


def _skriv_svaren(jobbet: Jobbet, svaren: dict[str, Any]) -> None:
    """Svaren för låtsas-`gh`, med jobbets rättigheter. En fork får aldrig skriva."""
    far_skriva = rattigheterna(jobbet.namnet).get("pull-requests") == "write"
    behorigheten = {} if far_skriva and not jobbet.laget.fran_fork else BARA_LASNING
    innehallet = json.dumps(svaren | SOM_I_CI | behorigheten)
    (jobbet.rot / "svar.json").write_text(innehallet, encoding="utf-8")


def _kor_stegen(jobbet: Jobbet, delarna: dict[str, Any]) -> None:
    jobbet.katalogen.mkdir(parents=True)
    jobbet.satt_miljon(delarna.get("env", {}))
    for steget in delarna["steps"]:
        if jobbet.ska_koras(steget):
            _kor_steget(jobbet, steget)


def _behovda(delarna: dict[str, Any]) -> list[str]:
    """Jobben i `needs`, som är ett namn eller en lista."""
    needs = delarna.get("needs", [])
    return [needs] if isinstance(needs, str) else needs


def _utfor_jobbet(korningen: Korningen, jobbet: Jobbet, svaren: dict[str, Any]) -> None:
    """Kör jobbet om villkoret säger det. `success()` i villkoret gäller jobben i `needs`."""
    delarna = jobbets_delar(jobbet.namnet)
    behovda = _behovda(delarna)
    jobbet.namnen |= korningen.namnen_fran(behovda)
    jobbet.misslyckat = any(korningen.resultaten[jobb] != "success" for jobb in behovda)
    korningen.resultaten[jobbet.namnet], korningen.utdata[jobbet.namnet] = "skipped", {}
    if not jobbet.ska_koras(delarna):
        return
    jobbet.misslyckat = False
    _skriv_svaren(jobbet, svaren)
    _kor_stegen(jobbet, delarna)
    korningen.jobben[jobbet.namnet] = jobbet
    korningen.resultaten[jobbet.namnet] = "failure" if jobbet.misslyckat else "success"
    korningen.utdata[jobbet.namnet] = {
        namn: jobbet.fyll_i(varde) for namn, varde in delarna.get("outputs", {}).items()
    }


def kor_jobben(
    katalog: Path, gh: Path, svaren: dict[str, Any], har_inloggning: bool = True
) -> Korningen:
    """Kör jobben när PR 21 blir klar för granskning."""
    return kor_laget(katalog, gh, svaren, Laget(har_inloggning=har_inloggning))


def kor_laget(katalog: Path, gh: Path, svaren: dict[str, Any], laget: Laget) -> Korningen:
    """Kör jobben för PR 21. `katalog/pr` har PR:ens filer, och `katalog/main` är `main`."""
    (katalog / "pr").mkdir(exist_ok=True)
    korningen = Korningen(katalog)
    for namnet in flodet()["jobs"]:
        _utfor_jobbet(korningen, Jobbet(namnet, katalog, gh, laget, laget.namnen()), svaren)
    return korningen
