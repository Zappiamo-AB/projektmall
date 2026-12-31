"""Kör jobbet i `.github/workflows/agentgranskning.yml` på låtsas, för proven av R9 punkt 7.

`kor_laget` går igenom stegen i ordning som GitHub gör: villkoret i `if` räknas ut, `run` körs på
riktigt med bash i PR:ens utcheckning, och svarskoden, `GITHUB_OUTPUT` och `GITHUB_ENV` avgör
resten av stegen. `gh` är `lasgh.py`. Undantagen är:

- `actions/checkout` av `main` länkar in katalogen `main` som `main-skript/`. Utcheckningen av
  PR:en tar bort den igen, som `git clean` i den riktiga gör.
- Steget med `anthropics/claude-code-action` körs inte. `granskad` säger om det skulle ha körts.
  `Laget` avgör om det lyckas och vilken fil det lämnar som `execution_file`.
- Steget `isolering` kräver sudo. Det räknas som lyckat.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from lasgh import AGAREN, BARA_LASNING, REPOT, borttagna_etiketter, kommentarerna

ROT = Path(__file__).resolve().parents[2]
FLODET = ROT / ".github" / "workflows" / "agentgranskning.yml"
MAIN_SKRIPT = "main-skript"
ACTIONEN = "anthropics/claude-code-action@"
UTCHECKNINGEN = "actions/checkout@"

INLOGGNINGEN = "secrets.CLAUDE_CODE_OAUTH_TOKEN"
PRENS_REPO = "github.event.pull_request.head.repo.full_name"
FORKEN = "nagon-annan/projektet"

# Händelsen: PR 21 blir klar för granskning, och inloggningen till Claude finns.
HANDELSEN = {
    "github.token": "prov-token",
    "github.repository": REPOT,
    "github.event.action": "ready_for_review",
    "github.event.number": "21",
    "github.event.pull_request.number": "21",
    "github.event.pull_request.user.login": AGAREN,
    PRENS_REPO: REPOT,
    INLOGGNINGEN: "prov-inloggning",
    "secrets.GITHUB_TOKEN": "prov-token",
}

ORDEN = re.compile(r"'[^']*'|[\w.-]+|&&|\|\||[!=]=|[!(),]")
OPERATORERNA = {"&&": " and ", "||": " or ", "!": " not ", "true": "True", "false": "False"}
STATUSFUNKTIONERNA = ("always", "success", "failure", "cancelled")


def _jobbet() -> dict[str, Any]:
    jobbet: dict[str, Any] = yaml.safe_load(FLODET.read_text(encoding="utf-8"))["jobs"]["granska"]
    return jobbet


def granskarens_steg() -> dict[str, Any]:
    """Steget med action:en som kör granskaren."""
    [steget] = [
        steg for steg in _jobbet()["steps"] if str(steg.get("uses", "")).startswith(ACTIONEN)
    ]
    return steget


# --- Läget i jobbet och uttrycken -----------------------------------------------------


def _som_text(varde: object) -> str:
    return str(varde).lower() if isinstance(varde, bool) else str(varde)


@dataclass(frozen=True)
class Laget:
    """Det som skiljer körningarna åt.

    Utan `har_inloggning` saknas hemligheten, som för en PR från en fork eller Dependabot.
    `fran_fork` ger PR:en en gren i ett annat repo och en token som bara får läsa. `etiketten`
    gör händelsen till `labeled`. `utskriften` är innehållet i filen som granskaren lämnar, och
    utan den lämnas ingen fil."""

    har_inloggning: bool = True
    fran_fork: bool = False
    etiketten: str = ""
    utskriften: str = ""
    granskaren_lyckas: bool = True

    def namnen(self) -> dict[str, str]:
        namnen = dict(HANDELSEN)
        if not self.har_inloggning:
            del namnen[INLOGGNINGEN]
        if self.fran_fork:
            namnen[PRENS_REPO] = FORKEN
        if self.etiketten:
            namnen |= {"github.event.action": "labeled", "github.event.label.name": self.etiketten}
        return namnen


@dataclass
class Jobbet:
    """Läget i jobbet. Ett namn som saknas i `namnen` är tomt, som hos GitHub."""

    pr: Path
    main: Path
    gh: Path
    laget: Laget
    namnen: dict[str, str]
    miljon: dict[str, str] = field(default_factory=dict)
    misslyckat: bool = False
    granskad: bool = False
    loggen: str = ""

    @property
    def kommentarerna(self) -> list[dict[str, str]]:
        return kommentarerna(self.pr.parent)

    @property
    def borttagna_etiketter(self) -> list[dict[str, str]]:
        return borttagna_etiketter(self.pr.parent)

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

    def ska_koras(self, steget: dict[str, Any]) -> bool:
        """Utan en statusfunktion i villkoret körs steget bara om inget tidigare har fallit."""
        villkoret = str(steget.get("if", "success()"))
        har_status = any(f"{namn}()" in villkoret for namn in STATUSFUNKTIONERNA)
        if self.misslyckat and not har_status:
            return False
        return bool(self.rakna(villkoret.replace("${{", "").replace("}}", "")))

    def satt_miljon(self, varden: dict[str, Any]) -> None:
        for namn, varde in varden.items():
            self.miljon[namn] = self.namnen[f"env.{namn}"] = self.fyll_i(varde)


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
    filerna = {namn: jobbet.pr.parent / namn for namn in namnen}
    for fil in filerna.values():
        fil.touch()
    return filerna


def _stegets_miljo(
    jobbet: Jobbet, steget: dict[str, Any], filerna: dict[str, Path]
) -> dict[str, str]:
    sokvagen = (jobbet.gh, Path(sys.executable).parent, os.environ["PATH"])
    return {
        **os.environ,
        **jobbet.miljon,
        **{namn: jobbet.fyll_i(varde) for namn, varde in steget.get("env", {}).items()},
        **{namn: str(fil) for namn, fil in filerna.items()},
        "PATH": os.pathsep.join(map(str, sokvagen)),
        "LASGH_SVAR": str(jobbet.pr.parent / "svar.json"),
        "GITHUB_REPOSITORY": REPOT,
        "GITHUB_WORKSPACE": str(jobbet.pr),
        "RUNNER_TEMP": str(jobbet.pr.parent),
    }


def _kor_skalet(jobbet: Jobbet, steget: dict[str, Any]) -> bool:
    filerna = _filerna(jobbet)
    korningen = subprocess.run(
        ("bash", "-e", "-c", jobbet.fyll_i(steget["run"])),
        cwd=jobbet.pr,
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
    malet = jobbet.pr / MAIN_SKRIPT
    if "path" not in installningarna:
        malet.unlink(missing_ok=True)
    elif (installningarna["path"], installningarna.get("ref")) == (MAIN_SKRIPT, "main"):
        malet.symlink_to(jobbet.main, target_is_directory=True)


def _granska(jobbet: Jobbet, steget: dict[str, Any]) -> bool:
    """Filen ligger i runnerns tillfälliga katalog, också när granskaren misslyckas."""
    jobbet.granskad = True
    if jobbet.laget.utskriften:
        filen = jobbet.pr.parent / "claude-execution-output.json"
        filen.write_text(jobbet.laget.utskriften, encoding="utf-8")
        jobbet.namnen[f"steps.{steget.get('id')}.outputs.execution_file"] = str(filen)
    return jobbet.laget.granskaren_lyckas


def _utfor(jobbet: Jobbet, steget: dict[str, Any]) -> bool:
    """Om steget lyckades."""
    if "run" in steget:
        return steget.get("id") == "isolering" or _kor_skalet(jobbet, steget)
    if steget["uses"].startswith(ACTIONEN):
        return _granska(jobbet, steget)
    if steget["uses"].startswith(UTCHECKNINGEN):
        _checka_ut(jobbet, steget.get("with", {}))
    return True


def _kor_steget(jobbet: Jobbet, steget: dict[str, Any]) -> None:
    lyckades = _utfor(jobbet, steget)
    jobbet.namnen[f"steps.{steget.get('id')}.outcome"] = "success" if lyckades else "failure"
    if not lyckades and not steget.get("continue-on-error"):
        jobbet.misslyckat = True


def kor_jobbet(
    katalog: Path, gh: Path, svaren: dict[str, Any], har_inloggning: bool = True
) -> Jobbet:
    """Kör jobbet när PR 21 blir klar för granskning."""
    return kor_laget(katalog, gh, svaren, Laget(har_inloggning=har_inloggning))


def kor_laget(katalog: Path, gh: Path, svaren: dict[str, Any], laget: Laget) -> Jobbet:
    """Kör jobbet för PR 21. `katalog/pr` är PR:ens utcheckning, och `katalog/main` är `main`."""
    behorigheten = BARA_LASNING if laget.fran_fork else {}
    (katalog / "svar.json").write_text(json.dumps(svaren | behorigheten), encoding="utf-8")
    jobbet = Jobbet(katalog / "pr", katalog / "main", gh, laget, laget.namnen())
    jobbet.pr.mkdir(exist_ok=True)
    jobbet.satt_miljon(_jobbet().get("env", {}))
    for steget in _jobbet()["steps"]:
        if jobbet.ska_koras(steget):
            _kor_steget(jobbet, steget)
    return jobbet
