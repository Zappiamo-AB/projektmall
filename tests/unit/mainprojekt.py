"""Ett tillfälligt git-repo med grenen `main` för proven av `scripts/kontrollera_main.py` (#58).

`Mainprojekt.bygg` skapar hela historiken med ett enda `git fast-import`, så att ett prov kan ha
hundratals commits. Skriptet körs som arbetsflödet kör det, som en egen process med repot som
aktuell katalog och låtsas-`gh` (`lasgh.py`) först i PATH. Git läser inte användarens
inställningar.

GitHub känner till varje commit. Den är osignerad och hör inte till någon PR, tills provet säger
något annat med `mergad` eller `svara_om`.
"""

import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import lasgh

ROT = Path(__file__).resolve().parents[2]
SKRIPTET = ROT / "scripts" / "kontrollera_main.py"

GRENENS_SENASTE = "f" * 40
DATUMET = 1_767_225_600


@dataclass(frozen=True)
class Commit:
    """En commit i historiken. `foraldrar` är platser bland commitarna i samma anrop av `bygg`.

    Utan `foraldrar` är föräldern commiten före. En tom tupel ger en rotcommit.
    """

    andrar: dict[str, str] = field(default_factory=dict)
    tar_bort: tuple[str, ...] = ()
    foraldrar: tuple[int, ...] | None = None
    datum: int = DATUMET


def pr_svar(sha: str, **avvikelser: Any) -> dict[str, Any]:
    """En PR som är mergad mot `main` med commiten, som GitHubs API beskriver den."""
    pr = {
        "number": 7,
        "state": "closed",
        "merged_at": "2026-12-30T10:00:00Z",
        "merge_commit_sha": sha,
        "base": {"ref": "main"},
        "head": {"ref": "gren", "sha": GRENENS_SENASTE},
    }
    return pr | avvikelser


def commit_svar(
    verifierad: bool = True, committer: str | None = "web-flow", namnet: str = "GitHub"
) -> dict[str, Any]:
    """En commit i API:t. `committer` är kontot och `namnet` är det som står i git."""
    return {
        "commit": {
            "committer": {"name": namnet, "email": "prov@example.com"},
            "verification": {"verified": verifierad},
        },
        "committer": None if committer is None else {"login": committer},
    }


# --- Historiken som en ström till `git fast-import` -----------------------------------


def _citerad(sokvag: str) -> bytes:
    """Sökvägen med varje byte i oktal form, så att alla tecken går att ha i ett filnamn."""
    return b'"%s"' % b"".join(b"\\%03o" % byte for byte in os.fsencode(sokvag))


def _data(text: str) -> bytes:
    innehallet = text.encode()
    return b"data %d\n%s\n" % (len(innehallet), innehallet)


def _foraldrarna(commit: Commit, plats: int) -> list[bytes]:
    platserna = commit.foraldrar
    if platserna is None:
        platserna = (plats - 1,) if plats else ()
    orden = (b"from", b"merge")
    return [b"%s :%d\n" % (ordet, p + 1) for ordet, p in zip(orden, platserna, strict=False)]


def _strommen(commit: Commit, plats: int) -> bytes:
    """Commiten på `main`. `reset` gör att den får just de föräldrar som står i den."""
    vem = b"Prov <prov@example.com> %d +0000" % commit.datum
    return b"".join(
        [
            b"reset refs/heads/main\n\ncommit refs/heads/main\n",
            b"mark :%d\nauthor %s\ncommitter %s\n" % (plats + 1, vem, vem),
            _data(f"prov {plats}"),
            *_foraldrarna(commit, plats),
            *(b"D %s\n" % _citerad(fil) for fil in commit.tar_bort),
            *(
                b"M 100644 inline %s\n%s" % (_citerad(fil), _data(text))
                for fil, text in commit.andrar.items()
            ),
            b"\n",
        ]
    )


# --- Projektet där skriptet körs ------------------------------------------------------


class Mainprojekt:
    def __init__(self, katalog: Path, gh_katalogen: Path) -> None:
        self.katalog = katalog
        self.repot = katalog / "repot"
        self.repot.mkdir()
        self._svaren: dict[str, Any] = {"api": {}}
        self._miljon = {
            "PATH": f"{gh_katalogen}{os.pathsep}{os.environ['PATH']}",
            "HOME": str(katalog),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            # Git letar annars efter ett repo ovanför den tillfälliga katalogen.
            "GIT_CEILING_DIRECTORIES": str(katalog),
            "GITHUB_REPOSITORY": lasgh.REPOT,
            "GH_TOKEN": "prov",
            "LASGH_SVAR": str(katalog / "svar.json"),
        }

    def _git(self, *argument: str, indata: bytes = b"") -> None:
        svaret = subprocess.run(
            ("git", *argument),
            cwd=self.repot,
            env=self._miljon,
            input=indata,
            capture_output=True,
            check=False,
        )
        assert svaret.returncode == 0, svaret.stderr.decode()

    def bygg(self, *commits: Commit) -> list[str]:
        """Skapar repot med commitarna, där den sista blir `main`, och ger deras SHA."""
        markena = self.katalog / "marken"
        strommen = b"".join(_strommen(commit, plats) for plats, commit in enumerate(commits))
        self._git("init", "--quiet", "--initial-branch=main")
        self._git("fast-import", "--quiet", f"--export-marks={markena}", indata=strommen)
        raderna = [rad.split() for rad in markena.read_text(encoding="utf-8").splitlines()]
        per_marke = {int(market.removeprefix(":")): sha for market, sha in raderna}
        sha_listan = [per_marke[plats + 1] for plats in range(len(commits))]
        for sha in sha_listan:
            self.svara_om(sha, [], commit_svar(verifierad=False, committer=None))
        return sha_listan

    def svara_om(self, sha: str, prs: list[dict[str, Any]], commit: dict[str, Any]) -> None:
        """Det som API:t svarar om commiten: PR:erna den hör till, och commiten själv."""
        self._svaren["api"][f"commits/{sha}/pulls"] = lasgh.sidor(prs)
        self._svaren["api"][f"commits/{sha}"] = lasgh.objekt({"sha": sha} | commit)

    def mergad(self, sha: str) -> None:
        """Commiten är mergen av en PR."""
        self.svara_om(sha, [pr_svar(sha)], commit_svar())

    def svara_med_fel(self, andpunkten: str, status: int) -> None:
        self._svaren["api"][andpunkten] = lasgh.fel(status)

    def anropen(self) -> list[str]:
        return lasgh.anropen(self.katalog)

    def kor(self, fran: str = "") -> subprocess.CompletedProcess[str]:
        # Python avslutar också med 2 när skriptet saknas.
        assert SKRIPTET.exists(), "scripts/kontrollera_main.py finns inte"
        (self.katalog / "svar.json").write_text(json.dumps(self._svaren), encoding="utf-8")
        return subprocess.run(
            (sys.executable, "-I", str(SKRIPTET)),
            cwd=self.repot,
            env=self._miljon | {"KONTROLLERA_MAIN_FRAN": fran},
            capture_output=True,
            text=True,
            check=False,
        )
