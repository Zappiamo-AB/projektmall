"""Skriptet som skapar nono-profilen för en autonom session (beslut R6)."""

import dataclasses
import fnmatch
import json
import posixpath
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import agentprofil as skript
from agentprojekt import Projekt
from exempelprojekt import EXEMPEL
from pythonversionen import fasta_tolken

WORKTREE = "/Users/agare/orca/exempel/Övergripande-frågor"
GITDIR = "/Users/agare/repon/exempel/.git"
EGEN_GITDATA = f"{GITDIR}/worktrees/overgripande"  # sessionens worktree i gits data
KLON = "/Users/agare/.local/share/exempel-agent/regler"
HEM = "/Users/agare/.local/share/exempel-agent/hem/djp-101500-4711"  # sessionens egen
CLAUDE_TOKEN = "op://valv/claude/credential"
GITCONFIG = "/Users/agare/.local/state/exempel-agent/sessioner/20261213-djp/delat/gitconfig"
REPO = "/repos/Zappiamo-AB/exempel"


@pytest.fixture(autouse=True)
def exempelprojektet(monkeypatch: pytest.MonkeyPatch) -> None:
    """Proven gäller exempelprojektet, inte mallens `agent/projekt.json`."""
    monkeypatch.setattr(skript, "PROJEKT", EXEMPEL)


def _session(codescene_token: str = "") -> skript.Session:
    return skript.Session(
        worktree=WORKTREE,
        gitdir=GITDIR,
        egen_gitdata=EGEN_GITDATA,
        gitconfig=GITCONFIG,
        klon=KLON,
        hem=HEM,
        claude_token=CLAUDE_TOKEN,
        codescene_token=codescene_token,
    )


def _profil(codescene_token: str = "") -> dict[str, object]:
    return skript.profil(_session(codescene_token))


def _regler() -> list[str]:
    return skript.skrivskydd(_session())


def _tillatna_anrop() -> list[dict[str, str]]:
    return skript.github_anrop()


def test_skydden_i_worktreen_gar_att_lasa_men_inte_skriva() -> None:
    regler = _regler()
    assert f'(deny file-write* (subpath "{WORKTREE}/.claude"))' in regler
    assert f'(deny file-write* (subpath "{WORKTREE}/.github"))' in regler
    assert f'(deny file-write* (subpath "{WORKTREE}/agent"))' in regler
    assert f'(deny file-write* (literal "{WORKTREE}/.mcp.json"))' in regler


def test_spec_kits_tillagg_ar_skrivskyddade() -> None:
    """En autonom session får inte stänga av hooken `issuekrav`."""
    regler = _regler()
    assert f'(deny file-write* (literal "{WORKTREE}/.specify/extensions.yml"))' in regler
    assert f'(deny file-write* (subpath "{WORKTREE}/.specify/extensions"))' in regler


def test_spec_kits_pekare_pa_specen_gar_att_skriva() -> None:
    """Varken `feature.json` eller hela `.specify` får ett förbud."""
    regler = _regler()
    assert f'(deny file-write* (subpath "{WORKTREE}/.specify"))' not in regler
    assert not [regel for regel in regler if "feature.json" in regel]


def test_skripten_som_skyddar_sessionen_ar_skrivskyddade() -> None:
    regler = _regler()
    skripten = (
        "agenttoken.py",
        "agentprofil.py",
        "agentskydd.py",
        "agentbetrodda.py",
        "agentflaggor.py",
        "agentkedja.py",
        "subagentskydd.py",
        "omradesskydd.py",
    )
    for skyddat in (*skripten, "agentsession.py", "agentstopp.py"):
        assert f'(deny file-write* (literal "{WORKTREE}/scripts/{skyddat}"))' in regler


@pytest.mark.parametrize(
    "skriptet",
    [
        "agarens_godkannande.py",
        "granskarens_kommandon.py",
        "konflikter.py",
        "kontrollera_main.py",
        "publicera_granskning.py",
        "uppgifter.py",
    ],
)
def test_skripten_som_ci_kor_ar_skrivskyddade(skriptet: str) -> None:
    """CI kör dem från `main` med rättigheter som en session inte har (#72)."""
    assert f'(deny file-write* (literal "{WORKTREE}/scripts/{skriptet}"))' in _regler()


def test_baslinjen_for_arkitekturgrinden_ar_skrivskyddad() -> None:
    """En autonom session får inte sänka ribban för arkitekturgrinden."""
    baslinjen = "config/arkitektur-baslinje.json"
    assert f'(deny file-write* (literal "{WORKTREE}/{baslinjen}"))' in _regler()


def test_kravmatrisens_baslinje_ar_skrivskyddad() -> None:
    """En autonom session får inte lägga till en lucka i baslinjen."""
    baslinjen = "config/kravmatris-baslinje.json"
    assert f'(deny file-write* (literal "{WORKTREE}/{baslinjen}"))' in _regler()


@pytest.mark.parametrize("fil", ["config/tackning-baslinje.json", "docs/matt/historik.json"])
def test_tackningens_baslinje_och_mattens_historik_ar_skrivskyddade(fil: str) -> None:
    """En autonom session får inte sänka täckningens ribba eller skriva om trenden."""
    assert f'(deny file-write* (literal "{WORKTREE}/{fil}"))' in _regler()


GIT = "/Users/agare/repon/exempel/\\.git"  # huvudrepots .git som mönster


def _git_regler() -> list[str]:
    return skript.skydda_git(_session())


def test_allt_i_gits_data_ar_skrivskyddat_om_inget_annat_sags() -> None:
    """Git läser pekare och inställningar på många ställen. Därför är allt nekat först, och
    bara det git behöver skriva släpps igenom, i stället för en lista över det som är farligt."""
    assert _git_regler()[0] == f'(deny file-write* (subpath "{GITDIR}"))'


def test_git_far_skriva_objekt_referenser_och_loggar() -> None:
    assert f'(allow file-write* (regex #"^{GIT}/(objects|refs|logs)/.+$"))' in _git_regler()


def test_katalogerna_for_objekt_och_referenser_gar_inte_att_byta_ut() -> None:
    """Mönstret kräver något efter katalogens namn, så katalogen själv är kvar under förbudet."""
    for regel in _git_regler():
        if regel.startswith("(allow"):
            assert "(objects|refs|logs)$" not in regel
            assert "/worktrees$" not in regel


EGEN = f"{GIT}/worktrees/overgripande"  # sessionens egen gitdata som mönster


def test_sessionens_worktree_far_skriva_sin_egen_gitdata() -> None:
    assert f'(allow file-write* (regex #"^{EGEN}/.+$"))' in _git_regler()


def test_andra_worktrees_gitdata_ar_skrivskyddad() -> None:
    """En session ska inte kunna köa filer eller flytta HEAD i en annan sessions worktree."""
    for regel in _git_regler():
        if regel.startswith("(allow"):
            assert "worktrees/[^/]+" not in regel


def test_egen_gitdata_maste_ligga_direkt_under_worktrees() -> None:
    for fel_plats in (GITDIR, f"{GITDIR}/worktrees", f"{GITDIR}/worktrees/a/b", HEM):
        with pytest.raises(skript.Profilfel):
            skript.skydda_git(dataclasses.replace(_session(), egen_gitdata=fel_plats))


def test_pekarfilerna_i_alla_worktrees_ar_skrivskyddade() -> None:
    """Förbudet står efter tillåtelsen ovan. I Seatbelt gäller den sista regeln som matchar."""
    regler = _git_regler()
    tillatelse = f'(allow file-write* (regex #"^{EGEN}/.+$"))'
    filer = "(commondir|gitdir|config|config\\.worktree)"
    forbud = f'(deny file-write* (regex #"^{GIT}/worktrees/[^/]+/{filer}$"))'
    assert regler.index(forbud) > regler.index(tillatelse)


def test_inget_i_roten_av_gits_data_ar_skrivbart_utom_det_git_behover() -> None:
    """`commondir`, `config`, `hooks` och `worktrees` i roten får ingen tillåtelse."""
    rot = f'(allow file-write* (regex #"^{GIT}/(packed-refs|shallow|gc\\.pid|gc\\.log)'
    tillatelser = [regel for regel in _git_regler() if regel.startswith("(allow")]
    i_roten = [regel for regel in tillatelser if regel.startswith(rot)]
    assert len(i_roten) == 1
    for farligt in ("commondir", "config", "hooks", "HEAD", "index"):
        assert farligt not in i_roten[0]


def test_worktreens_pekare_till_gits_data_ar_skrivskyddad() -> None:
    """Filen `.git` i en worktree säger var gits data ligger. En ändrad pekare kan få git att
    läsa en konfiguration som sessionen har skrivit, också utanför sandlådan."""
    assert f'(deny file-write* (literal "{WORKTREE}/.git"))' in _regler()


def test_inget_eget_repo_gar_att_skapa_inne_i_worktreen() -> None:
    """Ett repo i en underkatalog som läggs in som undermodul får sin konfiguration läst av
    `git status` i worktreen, också när ägaren eller Orca kör det utanför sandlådan."""
    worktree = "/Users/agare/orca/exempel/Övergripande-frågor"
    assert f'(deny file-write* (regex #"^{worktree}/(.+/)?\\.git(/.*)?$"))' in _regler()


def test_gits_regler_ingar_i_profilen_efter_ovriga_skrivskydd() -> None:
    regler = _regler()
    assert regler[-len(_git_regler()) :] == _git_regler()


def test_tecken_med_betydelse_i_ett_monster_tas_bokstavligt() -> None:
    assert skript.bokstavligt("/a.b/c+d") == "/a\\.b/c\\+d"


def test_en_sokvag_som_kan_bryta_en_regel_avvisas() -> None:
    session = dataclasses.replace(
        _session(), worktree='/Users/agare/prov")) (allow file-write* (subpath "/'
    )
    with pytest.raises(skript.Profilfel):
        skript.skrivskydd(session)


def test_en_relativ_sokvag_avvisas() -> None:
    session = dataclasses.replace(_session(), worktree="worktree")
    with pytest.raises(skript.Profilfel):
        skript.profil(session)


def test_skrivratt_bara_till_gits_data_och_agentens_katalog() -> None:
    filsystem = _profil()["filesystem"]
    assert isinstance(filsystem, dict)
    assert filsystem["allow"] == [GITDIR, HEM]


def test_klonen_med_reglerna_gar_bara_att_lasa() -> None:
    filsystem = _profil()["filesystem"]
    assert isinstance(filsystem, dict)
    assert KLON in filsystem["read"]
    assert KLON not in filsystem["allow"]


def test_token_hamtas_med_skriptet_i_klonen_inte_i_worktreen() -> None:
    hamtning = _profil()["credential_capture"]
    assert isinstance(hamtning, dict)
    for namn in ("github", "github_git"):
        kommando = hamtning[namn]["command"]
        assert kommando[3] == f"{KLON}/scripts/agenttoken.py"
        assert WORKTREE not in " ".join(kommando)
    assert hamtning["github_git"]["command"][-1] == "--git"


def test_proxyn_kor_token_skriptet_med_den_fasta_tolken_och_e_s() -> None:
    """Den fasta sökvägen och `-E -s` gör att PATH och miljövariabler inte kan byta tolk."""
    hamtning = _profil()["credential_capture"]
    assert isinstance(hamtning, dict)
    for namn in ("github", "github_git"):
        assert hamtning[namn]["command"][:3] == [fasta_tolken(), "-E", "-s"]


def test_natverket_ar_en_lista_over_tillatna_vardar() -> None:
    natverk = _profil()["network"]
    assert isinstance(natverk, dict)
    assert natverk["network_profile"] is None
    assert set(natverk["allow_domain"]) == {
        "api.anthropic.com",
        "api.github.com",
        "github.com",
        "pypi.org",
        "files.pythonhosted.org",
        "registry.npmjs.org",
    }


def test_merge_och_graphql_ar_inte_tillatna_anrop() -> None:
    for anrop in _tillatna_anrop():
        assert "merge" not in anrop["path"]
        assert "graphql" not in anrop["path"]
        assert "rulesets" not in anrop["path"]


def test_bara_lasning_ar_tillaten_utanfor_repot() -> None:
    for anrop in _tillatna_anrop():
        assert anrop["method"] == "GET" or anrop["path"].startswith(REPO)


def test_sessionen_kan_skapa_pr_och_kommentera() -> None:
    anrop = _tillatna_anrop()
    assert {"method": "POST", "path": f"{REPO}/pulls"} in anrop
    assert {"method": "POST", "path": f"{REPO}/issues/*/comments"} in anrop


def test_claude_loggar_in_genom_proxyn_med_token_fran_1password() -> None:
    natverk = _profil()["network"]
    assert isinstance(natverk, dict)
    vag = natverk["custom_credentials"]["anthropic"]
    assert vag["upstream"] == "https://api.anthropic.com"
    assert vag["credential_key"] == CLAUDE_TOKEN
    assert vag["env_var"] == "CLAUDE_CODE_OAUTH_TOKEN"


def test_platsen_for_claude_token_maste_vara_i_1password() -> None:
    session = dataclasses.replace(_session(), claude_token="sk-ant-inte-en-plats")
    with pytest.raises(skript.Profilfel):
        skript.profil(session)


def test_bara_en_kort_lista_miljovariabler_slapps_in() -> None:
    miljo = _profil()["environment"]
    assert isinstance(miljo, dict)
    tillatna = miljo["allow_vars"]
    assert "PATH" in tillatna
    assert "HOME" in tillatna
    for namn in tillatna:
        assert "TOKEN" not in namn
        assert not namn.startswith(("ORCA", "AGENT_", "OP_", "AWS"))


def test_sessionen_far_bara_skriva_i_sin_egen_katalog() -> None:
    """Starten skapar en ny katalog per session och skickar med den. Den gemensamma katalogen
    ovanför är inte skrivbar, så en session når inte en annan sessions konfiguration eller
    cachar, och kan inte lägga länkar där starten skriver."""
    filsystem = _profil()["filesystem"]
    assert isinstance(filsystem, dict)
    assert HEM in filsystem["allow"]
    assert posixpath.dirname(HEM) not in filsystem["allow"]


def test_claude_codes_konfiguration_ligger_i_sessionens_egen_katalog() -> None:
    """Inställningar, hooks och minne följer inte med mellan sessioner."""
    miljo = _profil()["environment"]
    assert isinstance(miljo, dict)
    assert miljo["set_vars"]["CLAUDE_CONFIG_DIR"] == f"{HEM}/claude"


def test_git_konfigurationen_ligger_dar_sessionen_bara_kan_lasa() -> None:
    """Starten skriver filen utanför agentens katalog. En fil i katalogen kunde en tidigare
    session ha bytt mot en länk, och då skriver starten över det länken pekar på."""
    profil = _profil()
    filsystem = profil["filesystem"]
    miljo = profil["environment"]
    assert isinstance(filsystem, dict)
    assert isinstance(miljo, dict)
    assert miljo["set_vars"]["GIT_CONFIG_GLOBAL"] == GITCONFIG
    assert filsystem["read_file"] == [GITCONFIG]


def test_git_konfigurationen_far_inte_ligga_dar_sessionen_kan_skriva() -> None:
    for skrivbar_plats in (f"{HEM}/gitconfig", f"{WORKTREE}/gitconfig", f"{GITDIR}/gitconfig"):
        with pytest.raises(skript.Profilfel):
            skript.profil(dataclasses.replace(_session(), gitconfig=skrivbar_plats))


def test_sessionen_far_egna_kataloger_for_konfiguration_och_cachar() -> None:
    miljo = _profil()["environment"]
    assert isinstance(miljo, dict)
    satta = miljo["set_vars"]
    assert satta["GH_CONFIG_DIR"] == f"{HEM}/gh"
    assert satta["UV_CACHE_DIR"] == f"{HEM}/uv-cache"
    assert satta["JSII_RUNTIME_PACKAGE_CACHE_ROOT"] == f"{HEM}/jsii-cache"


def test_utan_codescene_token_finns_ingen_hemlighet_i_miljon() -> None:
    assert "env_credentials" not in _profil()


def test_codescene_token_lases_fran_1password_nar_den_ar_angiven() -> None:
    profil = _profil(codescene_token="op://valv/codescene/credential")
    assert profil["env_credentials"] == {"op://valv/codescene/credential": "CS_ACCESS_TOKEN"}


def test_codescene_verktygets_cache_gar_att_lasa_men_inte_skriva() -> None:
    """MCP:n packar upp sitt verktyg i ägarens cache. Sandlådan läser det bara därifrån."""
    filsystem = _profil(codescene_token="op://valv/codescene/credential")["filesystem"]
    assert isinstance(filsystem, dict)
    assert skript.CODESCENE_CACHE in filsystem["read"]
    assert skript.CODESCENE_CACHE not in filsystem["allow"]


def test_codescene_nas_bara_nar_token_ar_angiven() -> None:
    utan = _profil()["network"]
    med = _profil(codescene_token="op://valv/codescene/credential")["network"]
    assert isinstance(utan, dict)
    assert isinstance(med, dict)
    assert set(med["allow_domain"]) - set(utan["allow_domain"]) == {"api.codescene.io"}


def test_codescene_far_en_egen_katalog_och_bara_granskningsverktygen() -> None:
    """Ägarens katalog för CodeScene-MCP:n har ägarens inloggning och nås inte från sandlådan."""
    miljo = _profil(codescene_token="op://valv/codescene/credential")["environment"]
    assert isinstance(miljo, dict)
    satta = miljo["set_vars"]
    assert satta["CS_CONFIG_DIR"] == f"{HEM}/codescene"
    verktyg = satta["CS_ENABLED_TOOLS"].split(",")
    assert "code_health_review" in verktyg
    for farligt in ("login", "logout", "set_config", "rules_config_set_rule"):
        assert farligt not in verktyg


def test_profilen_gar_att_skriva_som_json() -> None:
    assert json.loads(json.dumps(_profil()))["workdir"] == {"access": "readwrite"}


@pytest.mark.skipif(shutil.which("nono") is None, reason="nono är inte installerat")
def test_nono_godkanner_profilen(tmp_path: Path) -> None:
    fil = tmp_path / "profil.json"
    fil.write_text(json.dumps(_profil(codescene_token="op://valv/codescene/credential")))
    svar = subprocess.run(
        ("nono", "profile", "validate", str(fil)), capture_output=True, text=True, check=False
    )
    assert svar.returncode == 0, svar.stdout + svar.stderr


TJANSTEKONTOTS_VARIABLER = ("OP_SERVICE_ACCOUNT_TOKEN", "AGENT_TJANSTEKONTO_TOKEN")


def _poster_som_slapper_in(namn: str, profil: dict[str, object]) -> list[str]:
    """Posterna i `allow_vars` som släpper in variabeln. En post kan vara ett mönster (`LC_*`)."""
    miljo = profil["environment"]
    assert isinstance(miljo, dict)
    return [post for post in miljo["allow_vars"] if fnmatch.fnmatchcase(namn, post)]


@pytest.mark.parametrize("namn", TJANSTEKONTOTS_VARIABLER)
def test_tjanstekontots_token_nar_inte_sandladan(namn: str) -> None:
    """Starten ger token till nono och proxyn (beslut R6). Sandlådan ärver den inte."""
    profil = _profil()
    assert _poster_som_slapper_in(namn, profil) == []
    assert namn not in json.dumps(profil)


@pytest.mark.parametrize(
    ("monster", "namn"),
    [
        ("OP_*", "OP_SERVICE_ACCOUNT_TOKEN"),
        ("AGENT_*", "AGENT_TJANSTEKONTO_TOKEN"),
        ("*_TOKEN", "OP_SERVICE_ACCOUNT_TOKEN"),
        ("*", "AGENT_TJANSTEKONTO_TOKEN"),
    ],
)
def test_ett_monster_som_slapper_in_tjanstekontots_token_upptacks(
    monster: str, namn: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Visar att kontrollen ovan fångar ett mönster, inte bara variabelns exakta namn."""
    monkeypatch.setattr(skript, "TILLATNA_VARIABLER", (*skript.TILLATNA_VARIABLER, monster))
    assert _poster_som_slapper_in(namn, _profil()) == [monster]


def test_monstret_for_sprakvariabler_slapper_inte_in_tjanstekontots_token() -> None:
    """`LC_*` är mönstret som finns i listan. Det träffar språkvariablerna och inget annat här."""
    profil = _profil()
    assert _poster_som_slapper_in("LC_ALL", profil) == ["LC_*"]
    for namn in TJANSTEKONTOTS_VARIABLER:
        assert "LC_*" not in _poster_som_slapper_in(namn, profil)


# --- Projektets inställning ------------------------------------------------------------------


def test_profilen_heter_som_projektets_agent() -> None:
    meta = _profil()["meta"]
    assert isinstance(meta, dict)
    assert meta["name"] == "exempel-agent"


def test_nonos_bas_och_grupper_ar_projektets(monkeypatch: pytest.MonkeyPatch) -> None:
    go = dataclasses.replace(EXEMPEL, nono_bas="go-dev", nono_grupper=())
    monkeypatch.setattr(skript, "PROJEKT", go)
    profilen = _profil()
    assert profilen["extends"] == "go-dev"
    assert profilen["groups"] == {"include": []}


def test_projektets_skyddade_filer_och_kataloger_ar_skrivskyddade() -> None:
    regler = _regler()
    assert f'(deny file-write* (subpath "{WORKTREE}/infra"))' in regler
    assert f'(deny file-write* (literal "{WORKTREE}/config/prisregler.toml"))' in regler
    assert f'(deny file-write* (literal "{WORKTREE}/scripts/agentprojekt.py"))' in regler
    assert f'(deny file-write* (literal "{WORKTREE}/Makefile"))' in regler


def test_utan_projektets_vardar_nas_bara_github_och_anthropic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(skript, "PROJEKT", Projekt(namn="tomt", repo="Zappiamo-AB/tomt"))
    natverk = _profil()["network"]
    assert isinstance(natverk, dict)
    assert set(natverk["allow_domain"]) == {"api.anthropic.com", "api.github.com", "github.com"}


def test_github_anropen_galler_projektets_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(skript, "PROJEKT", Projekt(namn="go", repo="Zappiamo-AB/go"))
    skrivande = [anrop for anrop in _tillatna_anrop() if anrop["method"] != "GET"]
    assert skrivande
    assert all(anrop["path"].startswith("/repos/Zappiamo-AB/go/") for anrop in skrivande)
