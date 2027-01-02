"""Beslutet att hoppa över `make check` för en ändring i bara dokument (beslut R8 punkt 8, #85).

Proven kör `scripts/dokumentandring.py` som arbetsflödet kör det: en egen process i roten av ett
riktigt git-repo (`mainprojekt.py`), med ett låtsas-`gh` först i PATH. De flesta försöker få en
ändring som kräver hela kontrollen att slinka igenom som en dokumentändring.

Låtsas-`gh` svarar med GitHubs fulla JSON för `actions/workflows/ci.yml/runs` och
`actions/runs/<id>/jobs`. Det filtrerar på `head_sha`, `event`, `branch` och `status` och delar
upp svaret i sidor som GitHub gör. Det kan inte `--jq`.
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import lasgh
import pytest
from mainprojekt import Commit, Mainprojekt

ROT = Path(__file__).resolve().parents[2]
SKRIPTET = "scripts/dokumentandring.py"

KOD = "src/app.py"
DOK = "docs/drift.md"
MAKEFILE = "check: lint\n\ttrue\n\ncheck-dok: lint\n\ttrue\n"
GRENEN = "hangvar/issue-85"
OKAND_SHA = "a" * 40
KORNINGARNA = "actions/workflows/ci.yml/runs"
SUBMODULEN = "bibliotek"

Resultat = subprocess.CompletedProcess[str]

LATSAS_GH = """
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

FALTEN = ("-f", "--raw-field", "-F", "--field")
MED_VARDE = ("-H", "--header", "-X", "--method", *FALTEN)


def avsluta(texten, kod=1):
    print(f"gh: {texten}", file=sys.stderr)
    sys.exit(kod)


def tolka(argument):
    orden, flaggor, fragan = [], set(), []
    resten = iter(argument)
    for ordet in resten:
        if ordet in MED_VARDE:
            vardet = next(resten)
            fragan += [tuple(vardet.split("=", 1))] if ordet in FALTEN else []
        elif ordet.startswith("-"):
            flaggor.add(ordet)
        else:
            orden.append(ordet)
    return orden, flaggor, fragan


def stammer(korningen, fragan):
    falten = {"head_sha": "head_sha", "event": "event", "branch": "head_branch"}
    lika = all(korningen[f] == fragan[n] for n, f in falten.items() if n in fragan)
    status = fragan.get("status")
    return lika and status in (None, korningen["status"], korningen["conclusion"])


def main():
    svaren = json.loads(Path(os.environ["DOKGH_SVAR"]).read_text(encoding="utf-8"))
    if not os.environ.get("GH_TOKEN"):
        avsluta("GH_TOKEN saknas", 4)
    orden, flaggor, falten = tolka(sys.argv[1:])
    if orden[:1] != ["api"] or flaggor - {"--paginate", "--slurp"}:
        avsluta(f"låtsas-gh kan inte: {sys.argv[1:]}", 2)
    adressen = urlsplit(orden[1])
    fragan = dict(parse_qsl(adressen.query) + falten)
    andpunkten = adressen.path.lstrip("/").removeprefix(f"repos/{svaren['repot']}/")
    jobben = re.fullmatch(r"actions/runs/(\\d+)/jobs", andpunkten)
    if andpunkten == "actions/workflows/ci.yml/runs":
        nyckeln = "workflow_runs"
        poster = [k for k in svaren["korningar"] if stammer(k, fragan)]
    elif jobben and jobben[1] in svaren["jobben"]:
        nyckeln, poster = "jobs", svaren["jobben"][jobben[1]]
    else:
        avsluta("Not Found (HTTP 404)")
    felet = svaren["fel"].get(andpunkten)
    if felet == "http-500":
        avsluta("Server Error (HTTP 500)")
    if felet is not None:
        print(felet)
        return
    antal = min(int(fragan.get("per_page", 30)), 100)
    alla = [poster[i : i + antal] for i in range(0, len(poster), antal)] or [[]]
    sidan = int(fragan.get("page", 1))
    valda = alla if "--paginate" in flaggor else alla[sidan - 1 : sidan] or [[]]
    svar = [{"total_count": len(poster), nyckeln: posterna} for posterna in valda]
    if "--slurp" in flaggor:
        print(json.dumps(svar))
    else:
        print("".join(json.dumps(delen) for delen in svar))


main()
"""


# --- Jobben som GitHub beskriver dem ----------------------------------------------------


def _steget(namnet: str, utfallet: str | None) -> dict[str, Any]:
    status = "in_progress" if utfallet is None else "completed"
    return {"name": namnet, "status": status, "conclusion": utfallet}


def _jobbet(
    utfallet: str | None, check: str | None, namnet: str = "Projektets kontroller"
) -> dict[str, Any]:
    """Jobbet med utfallet för hela jobbet och för steget `make check`."""
    dok = "success" if check == "skipped" else "skipped"
    stegen = [
        _steget("Set up job", "success"),
        _steget("make check", check),
        _steget("make check-dok", dok),
    ]
    return {**_steget(namnet, utfallet), "steps": stegen}


VERKTYGEN = _jobbet("success", "success", "Arbetssättets verktyg")
GRON = _jobbet("success", "success")
ROD = _jobbet("failure", "failure")
HOPPAD = _jobbet("success", "skipped")
ROD_DOK = _jobbet("failure", "skipped")
AVBRUTEN = _jobbet("cancelled", "cancelled")
PAGAR = _jobbet(None, None)
UTAN_STEGET = {**GRON, "steps": [_steget("Set up job", "success")]}


# --- PR:en där skriptet körs ------------------------------------------------------------


class Pren(Mainprojekt):
    """En PR: commiten på `main` som den utgår från, PR:ens commits och deras körningar."""

    def __init__(self, katalog: Path, gh_katalogen: Path) -> None:
        super().__init__(katalog, gh_katalogen)
        (self.repot / "scripts").symlink_to(ROT / "scripts")
        self.makefile(MAKEFILE)
        self.bas = self.senaste = ""
        self.fel: dict[str, str] = {}
        self._korningar: list[dict[str, Any]] = []
        self._jobben: dict[str, list[dict[str, Any]]] = {}

    def makefile(self, innehallet: str) -> None:
        (self.repot / "Makefile").write_text(innehallet, encoding="utf-8")

    def skapa(self, *commits: Commit) -> list[str]:
        """Repot med en commit på `main` och sedan PR:ens commits. Ger alla SHA, `main` först."""
        basen = Commit({KOD: "start\n", DOK: "start\n", "Makefile": MAKEFILE})
        alla = self.bygg(basen, *commits)
        self.bas, self.senaste = alla[0], alla[-1]
        return alla

    def korning(self, sha: str, *jobben: dict[str, Any], **avvikelser: Any) -> str:
        """En ny körning av ci.yml för commiten, med jobbet för verktygen grönt. Ger dess id."""
        nummer = 9000 + len(self._korningar)
        utfallen = {jobbet["conclusion"] for jobbet in jobben}
        pagar = None in utfallen
        rott = next(iter(utfallen - {"success"}), "success")
        korningen = {
            "id": nummer,
            "name": "CI",
            "path": ".github/workflows/ci.yml",
            "head_sha": sha,
            "head_branch": GRENEN,
            "event": "pull_request",
            "status": "in_progress" if pagar else "completed",
            "conclusion": None if pagar else rott,
            "run_attempt": 1,
            "created_at": f"2027-01-02T10:{nummer % 60:02}:00Z",
        }
        self._korningar.insert(0, korningen | avvikelser)
        self._jobben[str(nummer)] = [VERKTYGEN, *jobben]
        return str(nummer)

    def submodul(self, commiten: str, tar_bort: str) -> str:
        """En ny commit sist i PR:en, där submodulen pekar på commiten och filen är borta."""
        self._git("read-tree", self.senaste)
        self._git("rm", "--cached", "--quiet", tar_bort)
        self._git("update-index", "--add", "--cacheinfo", f"160000,{commiten},{SUBMODULEN}")
        self._git("-c", "user.name=Prov", "-c", "user.email=prov@example.com", "commit", "-qm", "x")
        grenen = self.repot / ".git" / "refs" / "heads" / "main"
        self.senaste = grenen.read_text(encoding="utf-8").strip()
        return self.senaste

    def kor_skriptet(self, **variabler: str) -> Resultat:
        # Python avslutar med 2 när skriptet saknas, så säg det tydligt.
        assert (ROT / SKRIPTET).exists(), f"{SKRIPTET} finns inte"
        return self.kor_kommandot(sys.executable, SKRIPTET, **variabler)

    def kor_kommandot(self, *kommandot: str, **variabler: str) -> Resultat:
        """Kommandot i repots rot, med miljön som beslutssteget har i CI."""
        svaren = {
            "repot": lasgh.REPOT,
            "korningar": self._korningar,
            "jobben": self._jobben,
            "fel": self.fel,
        }
        (self.katalog / "dokgh.json").write_text(json.dumps(svaren), encoding="utf-8")
        miljon = {
            "GITHUB_EVENT_NAME": "pull_request",
            "BAS_SHA": self.bas,
            "HEAD_SHA": self.senaste,
            "HEAD_GREN": GRENEN,
            "GITHUB_OUTPUT": str(self.katalog / "utdata"),
            "GITHUB_STEP_SUMMARY": str(self.katalog / "sammanfattningen"),
            "DOKGH_SVAR": str(self.katalog / "dokgh.json"),
        }
        return subprocess.run(
            kommandot,
            cwd=self.repot,
            env=self._miljon | miljon | variabler,
            capture_output=True,
            text=True,
            check=False,
        )

    def sammanfattningen(self) -> str:
        return (self.katalog / "sammanfattningen").read_text(encoding="utf-8").strip()

    def utdata(self) -> dict[str, str]:
        raderna = (self.katalog / "utdata").read_text(encoding="utf-8").splitlines()
        delade = [rad.partition("=") for rad in raderna if rad]
        namnen = [namnet for namnet, _, _ in delade]
        assert len(namnen) == len(set(namnen)), f"samma utdata två gånger: {raderna}"
        return {namnet: vardet for namnet, _, vardet in delade}


@pytest.fixture(scope="module")
def gh_katalogen(tmp_path_factory: pytest.TempPathFactory) -> Path:
    katalogen = tmp_path_factory.mktemp("gh")
    gh = katalogen / "gh"
    gh.write_text(f"#!{sys.executable} -IS\n{LATSAS_GH}", encoding="utf-8")
    gh.chmod(0o755)
    return katalogen


@pytest.fixture
def pren(tmp_path: Path, gh_katalogen: Path) -> Pren:
    return Pren(tmp_path, gh_katalogen)


def _kor(pren: Pren, **variabler: str) -> dict[str, str]:
    """Skriptets utdata. Det avslutas alltid med 0 och säger alltid något i sammanfattningen."""
    resultatet = pren.kor_skriptet(**variabler)
    assert resultatet.returncode == 0, resultatet.stdout + resultatet.stderr
    assert "Traceback" not in resultatet.stderr, resultatet.stderr
    assert pren.sammanfattningen(), "sammanfattningen är tom"
    return pren.utdata()


def _allt_kors(pren: Pren, **variabler: str) -> None:
    assert _kor(pren, **variabler)["dokument"] == "nej", pren.sammanfattningen()


def _bara_dokument(pren: Pren, gron: str, korning: str, **variabler: str) -> None:
    utdata = _kor(pren, **variabler)
    assert utdata["dokument"] == "ja", pren.sammanfattningen()
    assert (utdata["gron"], utdata["korning"]) == (gron, korning)
    assert gron[:7] in pren.sammanfattningen()


def _gron_kod_och_sedan(pren: Pren, *commits: Commit) -> tuple[str, str]:
    """En grön commit med kod, följd av commitarna. Ger den gröna commiten och dess körning."""
    gron = pren.skapa(Commit({KOD: "ny\n"}), *commits)[1]
    return gron, pren.korning(gron, GRON)


# --- Motprov av låtsas-gh ---------------------------------------------------------------


def _hamta(pren: Pren, *argument: str) -> list[dict[str, Any]]:
    svaret = pren.kor_kommandot("gh", "api", *argument)
    assert svaret.returncode == 0, svaret.stderr
    sidorna: list[dict[str, Any]] = json.loads(svaret.stdout)
    return sidorna


def test_latsas_gh_filtrerar_och_delar_upp_i_sidor(pren: Pren) -> None:
    """Annars kan ett skript som inte läser alla sidor se rätt ut."""
    for nummer in range(31):
        pren.korning(f"{nummer:040}", GRON)
    korningarna = f"repos/{lasgh.REPOT}/{KORNINGARNA}"
    alla = ("--paginate", "--slurp")
    assert [len(s["workflow_runs"]) for s in _hamta(pren, *alla, korningarna)] == [30, 1]
    [sidan] = _hamta(pren, *alla, f"{korningarna}?head_sha={3:040}&branch=hangvar%2Fissue-85")
    assert [korningen["id"] for korningen in sidan["workflow_runs"]] == [9003]
    [jobben] = _hamta(pren, *alla, f"repos/{lasgh.REPOT}/actions/runs/9003/jobs")
    assert [jobbet["name"] for jobbet in jobben["jobs"]] == [VERKTYGEN["name"], GRON["name"]]


# --- Kedjan av commits ------------------------------------------------------------------

# Varje commit är filen den ändrar och jobbet i dess körning, eller None utan körning. Den sista
# är PR:ens senaste, vars egen körning pågår. Talet är den gröna commitens plats.
Kedja = list[tuple[str, dict[str, Any] | None]]
SIST_DOK = (DOK, PAGAR)

KEDJOR_MED_BARA_DOKUMENT: dict[str, tuple[Kedja, int]] = {
    "en_dokumentcommit": ([(KOD, GRON), SIST_DOK], 0),
    "flera_dokumentcommits": ([(KOD, GRON), (DOK, HOPPAD), (DOK, HOPPAD), SIST_DOK], 0),
    "den_senaste_grona": ([(KOD, GRON), (KOD, GRON), SIST_DOK], 1),
    "dokument_med_hela_kontrollen": ([(KOD, GRON), (DOK, GRON), SIST_DOK], 1),
    "gron_efter_rod": ([(KOD, ROD), (KOD, GRON), SIST_DOK], 1),
    "rod_dokumentkontroll": ([(KOD, GRON), (DOK, ROD_DOK), SIST_DOK], 0),
    "avbruten_dokumentcommit": ([(KOD, GRON), (DOK, AVBRUTEN), SIST_DOK], 0),
    "dokumentcommit_utan_korning": ([(KOD, GRON), (DOK, None), SIST_DOK], 0),
}
KEDJOR_MED_KOD: dict[str, Kedja] = {
    "koden_sist": [(KOD, GRON), (KOD, PAGAR)],
    "koden_efter_dokument": [(KOD, GRON), (DOK, HOPPAD), (KOD, PAGAR)],
    "rod_kod_fore_dokumentet": [(KOD, GRON), (KOD, ROD), SIST_DOK],
    "rod_kod_mellan_dokument": [(KOD, GRON), (DOK, HOPPAD), (KOD, ROD), SIST_DOK],
    "kod_utan_korning": [(KOD, GRON), (KOD, None), SIST_DOK],
    "kod_dar_kontrollen_hoppades_over": [(KOD, GRON), (KOD, HOPPAD), SIST_DOK],
    "avbruten_kod": [(KOD, GRON), (KOD, AVBRUTEN), SIST_DOK],
    "kod_som_annu_kors": [(KOD, GRON), (KOD, PAGAR), SIST_DOK],
    "ingen_gron": [(KOD, ROD), SIST_DOK],
    "bara_overhoppade": [(KOD, HOPPAD), (DOK, HOPPAD), SIST_DOK],
    "forsta_commiten": [SIST_DOK],
}


def _skapa_kedjan(pren: Pren, kedjan: Kedja) -> list[tuple[str, str]]:
    """Commitarna och deras körningar. Ger varje commits SHA och körningens id."""
    commitarna = [Commit({fil: f"{plats}\n"}) for plats, (fil, _) in enumerate(kedjan)]
    shas = pren.skapa(*commitarna)[1:]
    return [
        (sha, pren.korning(sha, jobbet) if jobbet else "")
        for sha, (_, jobbet) in zip(shas, kedjan, strict=True)
    ]


@pytest.mark.parametrize(
    ("kedjan", "platsen"),
    KEDJOR_MED_BARA_DOKUMENT.values(),
    ids=KEDJOR_MED_BARA_DOKUMENT.keys(),
)
def test_bara_dokument_efter_den_senaste_grona_commiten(
    pren: Pren, kedjan: Kedja, platsen: int
) -> None:
    _bara_dokument(pren, *_skapa_kedjan(pren, kedjan)[platsen])


@pytest.mark.parametrize("kedjan", KEDJOR_MED_KOD.values(), ids=KEDJOR_MED_KOD.keys())
def test_kod_efter_den_senaste_grona_commiten_kor_allt(pren: Pren, kedjan: Kedja) -> None:
    _skapa_kedjan(pren, kedjan)
    _allt_kors(pren)


def test_den_grona_commiten_hittas_bakom_fler_korningar_an_en_sida(pren: Pren) -> None:
    kedjan: Kedja = [(KOD, GRON), *[(DOK, HOPPAD)] * 31, SIST_DOK]
    _bara_dokument(pren, *_skapa_kedjan(pren, kedjan)[0])


def test_den_senaste_commiten_valjs_och_inte_den_senaste_korningen(pren: Pren) -> None:
    _, aldre, nyare, _ = pren.skapa(
        Commit({KOD: "1\n"}), Commit({KOD: "2\n"}), Commit({DOK: "3\n"})
    )
    korningen = pren.korning(nyare, GRON)
    pren.korning(aldre, GRON)
    _bara_dokument(pren, nyare, korningen)


# --- Vad som räknas som en grön commit --------------------------------------------------


@pytest.mark.parametrize(
    "jobben",
    [
        [_jobbet("failure", "success")],
        [_jobbet("success", "failure")],
        [_jobbet("cancelled", "success")],
        [_jobbet(None, "success")],
        [UTAN_STEGET],
        [_jobbet("success", "success", "Ett annat jobb")],
        [],
    ],
    ids=[
        "jobbet_rott",
        "steget_rott",
        "jobbet_avbrutet",
        "jobbet_pagar",
        "steget_saknas",
        "fel_jobb",
        "jobbet_saknas",
    ],
)
def test_bade_jobbet_och_steget_maste_vara_grona(pren: Pren, jobben: list[dict[str, Any]]) -> None:
    koden = pren.skapa(Commit({KOD: "ny\n"}), Commit({DOK: "ny\n"}))[1]
    pren.korning(koden, *jobben)
    _allt_kors(pren)


def test_ett_annat_rott_jobb_i_korningen_hindrar_inte(pren: Pren) -> None:
    koden = pren.skapa(Commit({KOD: "ny\n"}), Commit({DOK: "ny\n"}))[1]
    korningen = pren.korning(koden, GRON, _jobbet("failure", "failure", "Ett annat jobb"))
    _bara_dokument(pren, koden, korningen)


def test_jobbet_hittas_bakom_fler_jobb_an_en_sida(pren: Pren) -> None:
    koden = pren.skapa(Commit({KOD: "ny\n"}), Commit({DOK: "ny\n"}))[1]
    andra = [_jobbet("success", "success", f"Jobb {nummer}") for nummer in range(31)]
    _bara_dokument(pren, koden, pren.korning(koden, *andra, GRON))


def test_en_gron_commit_pa_main_raknas_inte(pren: Pren) -> None:
    pren.skapa(Commit({DOK: "ny\n"}))
    pren.korning(pren.bas, GRON)
    pren.korning(pren.bas, GRON, event="push", head_branch="main")
    _allt_kors(pren)


# --- Flera körningar av samma commit ----------------------------------------------------


@pytest.mark.parametrize(
    "senaste",
    [ROD, AVBRUTEN, PAGAR, HOPPAD],
    ids=["rod", "avbruten", "pagar", "hoppad"],
)
def test_en_gron_korning_raknas_inte_nar_commitens_senaste_inte_ar_gron(
    pren: Pren, senaste: dict[str, Any]
) -> None:
    gron, _ = _gron_kod_och_sedan(pren, Commit({DOK: "ny\n"}))
    pren.korning(gron, senaste)
    _allt_kors(pren)


@pytest.mark.parametrize("forsta", [ROD, GRON], ids=["rod_forst", "gron_forst"])
def test_commitens_senaste_grona_korning_galler(pren: Pren, forsta: dict[str, Any]) -> None:
    koden = pren.skapa(Commit({KOD: "ny\n"}), Commit({DOK: "ny\n"}))[1]
    pren.korning(koden, forsta)
    _bara_dokument(pren, koden, pren.korning(koden, GRON))


def test_en_commit_vars_senaste_korning_ar_rod_hoppas_over_i_sokningen(pren: Pren) -> None:
    forsta, (dokumentet, _), _ = _skapa_kedjan(pren, [(KOD, GRON), (DOK, GRON), SIST_DOK])
    pren.korning(dokumentet, ROD)
    _bara_dokument(pren, *forsta)


def test_en_gron_korning_av_den_senaste_commiten_racker_inte(pren: Pren) -> None:
    """PR:en har öppnats igen, så den senaste commiten körs en gång till."""
    _skapa_kedjan(pren, [(KOD, ROD), (DOK, GRON)])
    pren.korning(pren.senaste, PAGAR)
    _allt_kors(pren)


def test_den_senaste_commiten_jamfors_med_en_tidigare_nar_pren_oppnas_igen(pren: Pren) -> None:
    forsta, _ = _skapa_kedjan(pren, [(KOD, GRON), (DOK, GRON)])
    pren.korning(pren.senaste, PAGAR)
    _bara_dokument(pren, *forsta)


# --- Vad som är ett dokument ------------------------------------------------------------

DOKUMENTEN = (
    "specs/001-prov/spec.md",
    "specs/001-prov/contracts/api.md",
    "docs/doman/ordlista.md",
    "docs/CLAUDE.md",
    "docs/årsöversikt för drift.md",
    "CLAUDE.md",
    "README.md",
    ".specify/memory/constitution.md",
)
INTE_DOKUMENT = (
    "specs/001-prov/contracts/api.yaml",
    "specs/001-prov/data.json",
    "docs/matt/historik.json",
    "docs/skript.py",
    "docs/a.md.py",
    "docs/amd",
    "docs.md",
    "mydocs/a.md",
    "src/docs/a.md",
    "src/README.md",
    "src/CLAUDE.md",
    "README.md/kod.py",
    "SECURITY.md",
    ".specify/memory/annat.md",
    ".specify/templates/spec-template.md",
    ".claude/skills/prov/SKILL.md",
    ".github/pull_request_template.md",
    ".github/workflows/ci.yml",
    "config/grindar.json",
    "Makefile",
    "scripts/kod.py\ndocs/a.md",
    "CLAUDE.md\n",
)


def test_dokumenten_i_listan_hoppar_over_kontrollen(pren: Pren) -> None:
    _bara_dokument(pren, *_gron_kod_och_sedan(pren, Commit(dict.fromkeys(DOKUMENTEN, "ny\n"))))


@pytest.mark.parametrize("filen", INTE_DOKUMENT)
def test_en_annan_fil_kor_allt_ocksa_ihop_med_dokument(pren: Pren, filen: str) -> None:
    _gron_kod_och_sedan(pren, Commit({DOK: "ny\n", filen: "ny\n"}))
    _allt_kors(pren)


# --- Namnbyten och borttagna filer ------------------------------------------------------

INNEHALLET = "".join(f"rad {nummer}\n" for nummer in range(20))


def _flytta(pren: Pren, fran: str, till: str) -> tuple[str, str]:
    """En grön commit med filen, och sedan en commit som bara byter namn på den."""
    _, gron, _ = pren.skapa(
        Commit({fran: INNEHALLET}), Commit({till: INNEHALLET}, tar_bort=(fran,))
    )
    return gron, pren.korning(gron, GRON)


@pytest.mark.parametrize(
    ("fran", "till"),
    [
        ("src/regler.py", "docs/regler.md"),
        ("docs/regler.md", "src/regler.py"),
        ("docs/regler.md", "docs/regler.yaml"),
        (".claude/regler.md", "docs/regler.md"),
    ],
    ids=["in_i_dokumenten", "ut_ur_dokumenten", "ny_andelse", "fran_claude"],
)
def test_ett_namnbyte_raknas_med_bada_namnen(pren: Pren, fran: str, till: str) -> None:
    _flytta(pren, fran, till)
    _allt_kors(pren)


def test_ett_namnbyte_bland_dokumenten_ar_en_dokumentandring(pren: Pren) -> None:
    _bara_dokument(pren, *_flytta(pren, "docs/gammal.md", "specs/001-prov/ny.md"))


def test_en_borttagen_kodfil_kor_allt(pren: Pren) -> None:
    _gron_kod_och_sedan(pren, Commit({DOK: "ny\n"}, tar_bort=(KOD,)))
    _allt_kors(pren)


def test_ett_borttaget_dokument_ar_en_dokumentandring(pren: Pren) -> None:
    _bara_dokument(pren, *_gron_kod_och_sedan(pren, Commit(tar_bort=(DOK,))))


def test_en_submodul_som_git_ignorerar_kor_allt(pren: Pren) -> None:
    """Med `ignore = all` visar `git diff` inte submodulen om den inte ombeds göra det."""
    modulerna = f'[submodule "{SUBMODULEN}"]\n\tpath = {SUBMODULEN}\n\turl = x\n\tignore = all\n'
    (pren.repot / ".gitmodules").write_text(modulerna, encoding="utf-8")
    pren.skapa(Commit({KOD: "ny\n", ".gitmodules": modulerna}), Commit({DOK: "ny\n"}))
    pren.korning(pren.submodul("1" * 40, tar_bort=KOD), GRON)
    pren.submodul("2" * 40, tar_bort=DOK)
    _allt_kors(pren)


# --- Historiken i git -------------------------------------------------------------------


@pytest.mark.parametrize("finns_i_repot", [True, False], ids=["i_repot", "okand_i_repot"])
def test_en_ombaserad_gren_kor_allt(pren: Pren, finns_i_repot: bool) -> None:
    """Den gröna commiten är inte en föregångare, men bara dokument skiljer."""
    _, gammal, _, _ = pren.skapa(
        Commit({KOD: "ny\n"}),
        Commit({KOD: "ny\n"}, foraldrar=(0,)),
        Commit({DOK: "ny\n"}),
    )
    pren.korning(gammal if finns_i_repot else OKAND_SHA, GRON)
    _allt_kors(pren)


def _force_push_bakat(pren: Pren, ny: Commit) -> tuple[str, str]:
    """Grenen hade två gröna commits. Den andra är borta, och den nya följer på den första.
    Ger den första och dess körning."""
    _, kvar, borta, _ = pren.skapa(Commit({KOD: "1\n"}), Commit({KOD: "2\n"}), ny)
    korningen = pren.korning(kvar, GRON)
    pren.korning(borta, GRON)
    return kvar, korningen


def test_efter_en_force_push_bakat_raknas_commiten_som_finns_kvar(pren: Pren) -> None:
    _bara_dokument(pren, *_force_push_bakat(pren, Commit({DOK: "ny\n"}, foraldrar=(1,))))


def test_koden_i_en_bortpushad_gron_commit_raknas_inte_som_provad(pren: Pren) -> None:
    """Mot den bortpushade commiten skiljer bara dokument, men mot den som finns kvar också kod."""
    _force_push_bakat(pren, Commit({KOD: "2\n", DOK: "ny\n"}, foraldrar=(1,)))
    _allt_kors(pren)


# Platserna: 0 är `main`, 1 PR:ens kod, 2 en ny commit på `main` och 3 mergen av den i PR:en.
MAIN_IN_I_PREN = (
    Commit({KOD: "ny\n"}),
    Commit({"docs/fran-main.md": "ny\n"}, foraldrar=(0,)),
    Commit({"docs/fran-main.md": "ny\n"}, foraldrar=(1, 2)),
)


@pytest.mark.parametrize("efter", [(), (Commit({DOK: "ny\n"}),)], ids=["sist", "fore_dokument"])
def test_en_merge_commit_efter_den_grona_kor_allt(pren: Pren, efter: tuple[Commit, ...]) -> None:
    alla = pren.skapa(*MAIN_IN_I_PREN, *efter)
    pren.bas = alla[2]
    pren.korning(alla[1], GRON)
    _allt_kors(pren)


def test_en_merge_commit_som_sjalv_ar_gron_hindrar_inte(pren: Pren) -> None:
    alla = pren.skapa(*MAIN_IN_I_PREN, Commit({DOK: "ny\n"}))
    pren.bas = alla[2]
    _bara_dokument(pren, alla[3], pren.korning(alla[3], GRON))


def test_prens_bas_behover_inte_vara_en_foregangare(pren: Pren) -> None:
    """`main` har gått vidare sedan grenen skapades."""
    _, nya_main, gron, _ = pren.skapa(
        Commit({KOD: "main\n"}), Commit({KOD: "ny\n"}, foraldrar=(0,)), Commit({DOK: "ny\n"})
    )
    pren.bas = nya_main
    _bara_dokument(pren, gron, pren.korning(gron, GRON))


def test_utcheckningens_merge_commit_jamfors_inte(pren: Pren) -> None:
    """CI checkar ut mergen av PR:en med `main`, men `HEAD_SHA` är PR:ens senaste commit."""
    alla = pren.skapa(
        Commit({KOD: "ny\n"}),
        Commit({DOK: "ny\n"}),
        Commit({KOD: "ny\n", DOK: "ny\n"}, foraldrar=(0, 2)),
    )
    pren.senaste = alla[2]
    _bara_dokument(pren, alla[1], pren.korning(alla[1], GRON))


@pytest.mark.parametrize(
    "commits",
    [(Commit(),), (Commit({DOK: "ny\n"}), Commit({DOK: "start\n"}))],
    ids=["tom_commit", "andrat_tillbaka"],
)
def test_ingen_andring_kor_allt(pren: Pren, commits: tuple[Commit, ...]) -> None:
    _gron_kod_och_sedan(pren, *commits)
    _allt_kors(pren)


# --- Det som alltid kör allt ------------------------------------------------------------


@pytest.fixture
def dokumentpren(pren: Pren) -> Pren:
    """En PR där bara dokument har ändrats sedan den gröna commiten."""
    _gron_kod_och_sedan(pren, Commit({DOK: "ny\n"}))
    return pren


def test_push_till_main_kor_allt(dokumentpren: Pren) -> None:
    _allt_kors(dokumentpren, GITHUB_EVENT_NAME="push")


@pytest.mark.parametrize(
    "innehallet",
    [
        "check:\n\ttrue\n",
        "check:\n\ttrue\n# check-dok: lint\n",
        "check:\n\ttrue\ncheck-dokument:\n\ttrue\n",
        ".PHONY: check check-dok\ncheck:\n\tmake check-dok\n",
    ],
    ids=["saknas", "bortkommenterat", "langre_namn", "bara_namnt"],
)
def test_en_makefile_utan_malet_check_dok_kor_allt(dokumentpren: Pren, innehallet: str) -> None:
    dokumentpren.makefile(innehallet)
    _allt_kors(dokumentpren)


def test_ett_projekt_utan_makefile_kor_allt(dokumentpren: Pren) -> None:
    (dokumentpren.repot / "Makefile").unlink()
    _allt_kors(dokumentpren)


@pytest.mark.parametrize("vardet", ["", "0" * 40, "--inte-en-commit"])
@pytest.mark.parametrize("variabeln", ["BAS_SHA", "HEAD_SHA"])
def test_en_jamforelse_som_misslyckas_kor_allt(
    dokumentpren: Pren, variabeln: str, vardet: str
) -> None:
    _allt_kors(dokumentpren, **{variabeln: vardet})


@pytest.mark.parametrize("felet", ["http-500", "", "inte json", "{}", "[]", "null"])
@pytest.mark.parametrize("for_jobben", [False, True], ids=["korningarna", "jobben"])
def test_ett_fel_fran_github_kor_allt(pren: Pren, for_jobben: bool, felet: str) -> None:
    _, korningen = _gron_kod_och_sedan(pren, Commit({DOK: "ny\n"}))
    andpunkten = f"actions/runs/{korningen}/jobs" if for_jobben else KORNINGARNA
    pren.fel[andpunkten] = felet
    _allt_kors(pren)


def test_ett_fel_for_en_senare_commit_ger_inte_en_aldre_gron(pren: Pren) -> None:
    _, (_, senare), _ = _skapa_kedjan(pren, [(KOD, GRON), (DOK, GRON), SIST_DOK])
    pren.fel[f"actions/runs/{senare}/jobs"] = "http-500"
    _allt_kors(pren)


def test_utan_token_kors_allt(dokumentpren: Pren) -> None:
    _allt_kors(dokumentpren, GH_TOKEN="")


# --- Grenens namn och sammanfattningen --------------------------------------------------


def test_tecken_i_grenens_namn_andrar_inte_fragan(pren: Pren) -> None:
    grenen = "fix/c++&event=push#1"
    _, gron, _ = pren.skapa(Commit({KOD: "ny\n"}), Commit({DOK: "ny\n"}))
    korningen = pren.korning(gron, GRON, head_branch=grenen)
    _bara_dokument(pren, gron, korningen, HEAD_GREN=grenen)


def _skalet(pren: Pren, **variabler: str) -> str:
    """Varför allt körs. Filerna tas bort, så att nästa körning börjar med tomma."""
    _allt_kors(pren, **variabler)
    texten = pren.sammanfattningen()
    for namnet in ("sammanfattningen", "utdata"):
        (pren.katalog / namnet).unlink()
    return texten


def test_sammanfattningen_skiljer_pa_skalen(pren: Pren) -> None:
    """Push, ingen grön commit och en ändring i kod är olika skäl till att allt körs."""
    koden = pren.skapa(Commit({KOD: "1\n"}), Commit({KOD: "2\n"}))[1]
    skalen = [_skalet(pren, GITHUB_EVENT_NAME="push"), _skalet(pren)]
    pren.korning(koden, GRON)
    skalen.append(_skalet(pren))
    assert len(set(skalen)) == 3, skalen
