"""Skapar nono-profilen för en autonom session (beslut R6).

Profilen säger vad sandlådan får göra. Den skapas per session, eftersom skrivskydden kräver
hela sökvägar till sessionens worktree. Körs av `agent/start.sh` **utanför sandlådan**, från
klonen av `main`, och skriver profilen som JSON på stdout:

    python3 scripts/agentprofil.py --worktree <sökväg> --gitdir <sökväg> \\
        --egen-gitdata <sökväg> --gitconfig <sökväg> \\
        --klon <sökväg> --hem <sökväg> --claude-token op://... [--codescene-token op://...]

- Skrivrätt: sessionens worktree och sessionens egen katalog, som starten skapar ny varje
  gång. Den gemensamma katalogen ovanför är inte skrivbar. I huvudrepots `.git` bara det git
  behöver skriva: objekt, referenser, loggar och sessionens egen gitdata.
- Skrivskyddat: kärnan och projektets skyddade filer (`scripts/agentskyddat.py`) och allt
  annat i `.git`, till exempel `config`, `hooks` och pekarfilerna. Inget eget repo kan
  skapas under worktreen. Inget under `/opt/homebrew`, där den fasta tolken ligger (beslut R1).
- Står kvar: katalogerna ovanför det skyddade och worktreens rot. De går inte att flytta, byta
  ut, ta bort eller skapa som länk, men det oskyddade i dem är skrivbart.
- Nätverk: bara GitHub, Anthropic och projektets värdar i `agent/projekt.json`. GitHub och
  Anthropic nås genom nonos proxy, som lägger på inloggningen. Sessionen ser bara en skenbar
  token.
- GitHub: bara anropen i `github_anrop`. Merge, rulesets och GraphQL är inte med.

Skriptet använder bara standardbiblioteket, så att det går att köra utan `uv sync`.
"""

# Starten kör skriptet med Homebrews Python i versionen i .python-version (beslut R1).
from __future__ import annotations

import argparse
import json
import posixpath
import sys
from dataclasses import dataclass

import agentprojekt
import agentskyddat

# Den fasta tolken (beslut R1) står i `agentprojekt.fasta_tolken`. `-E` och `-s` gör att python
# inte läser `PYTHONPATH` och liknande ur miljön, så att PATH och miljövariabler inte kan byta
# tolk eller moduler.
PYTHONFLAGGOR = ("-E", "-s")
# `-E -s` stänger inte `.pth`-filer i tolkens egen `site-packages`, så sessionen får inte
# skriva någonstans under Homebrew, oavsett vad nonos bas och grupperna tillåter (beslut R1).
HOMEBREW = "/opt/homebrew"
MONSTERTECKEN = frozenset(".^$*+?()[]{}|")
ARGUMENT = (
    "worktree",
    "gitdir",
    "egen-gitdata",
    "gitconfig",
    "klon",
    "hem",
    "claude-token",
)
# GitHub och Anthropic nås i alla projekt. Projektets nätverksvärdar, skyddade filer och
# kataloger står i `agent/projekt.json` (scripts/agentprojekt.py, scripts/agentskyddat.py).
KARNANS_VARDAR = ("api.anthropic.com", "api.github.com", "github.com")
PROJEKT = agentprojekt.las(agentprojekt.STANDARDFIL)
CODESCENE_VARD = "api.codescene.io"
CODESCENE_CACHE = "$HOME/Library/Caches/codehealth-mcp"  # nono byter ut $HOME
# Bara verktygen som granskar kod. En session ska inte kunna logga in, logga ut eller ändra
# reglerna för kodhälsa.
CODESCENE_VERKTYG = (
    "code_health_review",
    "code_health_score",
    "pre_commit_code_health_safeguard",
    "analyze_change_set",
    "explain_code_health",
)
TILLATNA_VARIABLER = (
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "SHELL",
    "TERM",
    "COLORTERM",
    "TMPDIR",
    "LANG",
    "LC_*",
)
# Token-skriptet läser nyckeln i 1Password. Ägaren hinner godkänna inom två minuter, och
# token sparas i proxyns minne i 50 minuter. En session får ta högst 35.
HAMTNING_TIDSGRANS = 120
HAMTNING_SPARAS = 3000


class Profilfel(Exception):
    """Ett fel i indata som ska visas för ägaren."""


@dataclass(frozen=True)
class Session:
    worktree: str
    gitdir: str  # huvudrepots .git, som alla worktrees delar
    egen_gitdata: str  # sessionens worktree i gits data: <gitdir>/worktrees/<namn>
    gitconfig: str  # sessionens git-konfiguration, skriven av starten utanför agentens katalog
    klon: str  # klonen av main med reglerna, som sandlådan bara får läsa
    hem: str  # sessionens egen katalog för konfiguration och cachar, skapad av starten
    claude_token: str  # plats i 1Password för token från `claude setup-token`
    codescene_token: str  # plats i 1Password, eller tom text om CodeScene inte används


def kontrollera_sokvag(sokvag: str) -> str:
    """En sökväg skrivs in i en Seatbelt-regel och får inte kunna avsluta den."""
    if not sokvag.startswith("/"):
        raise Profilfel(f"Sökvägen måste vara fullständig: {sokvag}")
    if '"' in sokvag or "\\" in sokvag:
        raise Profilfel(f"Sökvägen får inte innehålla citattecken eller bakstreck: {sokvag}")
    return sokvag


def kontrollera_gitconfig(session: Session) -> str:
    """Starten skriver filen utanför sandlådan. Den får inte ligga där en session kan skriva,
    för då kan en tidigare session ha bytt den mot en länk till en av ägarens filer."""
    for skrivbart in (session.hem, session.worktree, session.gitdir):
        if session.gitconfig.startswith(f"{skrivbart}/"):
            raise Profilfel(f"Git-konfigurationen får inte ligga i {skrivbart}.")
    return kontrollera_sokvag(session.gitconfig)


def kontrollera_plats(plats: str) -> str:
    if not plats.startswith("op://"):
        raise Profilfel(
            "En hemlighet anges som en plats i 1Password (op://...), inte som ett värde."
        )
    return plats


def _skrivskydda_katalog(sokvag: str) -> str:
    return f'(deny file-write* (subpath "{kontrollera_sokvag(sokvag)}"))'


def _skrivskydda_sokvagen(sokvag: str) -> str:
    """Gäller bara sökvägen själv: en fil, eller en katalog men inte innehållet i den."""
    return f'(deny file-write* (literal "{kontrollera_sokvag(sokvag)}"))'


def bokstavligt(sokvag: str) -> str:
    """Sökvägen som mönster, där tecken som betyder något i ett mönster tas bokstavligt."""
    return "".join(f"\\{tecken}" if tecken in MONSTERTECKEN else tecken for tecken in sokvag)


def kontrollera_egen_gitdata(session: Session) -> str:
    """Sessionens gitdata ska vara en katalog direkt under `<gitdir>/worktrees`."""
    worktrees = f"{session.gitdir}/worktrees"
    egen = session.egen_gitdata.rstrip("/")
    if posixpath.dirname(egen) != worktrees:
        raise Profilfel(f"Worktreens gitdata ska ligga direkt under {worktrees}: {egen}")
    return kontrollera_sokvag(egen)


def skydda_git(session: Session) -> list[str]:
    """Regler för huvudrepots `.git`: allt är skrivskyddat utom det git behöver skriva.

    Git läser pekare och inställningar på många ställen i sin data (`config`, `hooks`,
    `commondir`, `worktrees/<namn>/gitdir` med flera), också när ägaren eller Orca kör git
    utanför sandlådan. En ändrad pekare kan leda git till en konfiguration som sessionen har
    skrivit, och den kan köra kommandon. Därför nekas allt först, och bara data släpps igenom.
    Av worktreernas gitdata är bara sessionens egen skrivbar, så att en session inte kan köa
    filer eller flytta HEAD i en annan worktree.

    I Seatbelt gäller den sista regeln som matchar, så ordningen här betyder något. Mönstren
    kräver något efter katalogens namn. Katalogerna själva går därför inte att ta bort, byta
    namn på eller ersätta med en länk.
    """
    git = bokstavligt(kontrollera_sokvag(session.gitdir))
    egen = bokstavligt(kontrollera_egen_gitdata(session))
    rotfiler = "(packed-refs|shallow|gc\\.pid|gc\\.log)(\\.lock|\\.new)?"
    pekare = "(commondir|gitdir|config|config\\.worktree)"
    return [
        _skrivskydda_katalog(session.gitdir),
        f'(allow file-write* (regex #"^{git}/(objects|refs|logs)/.+$"))',
        f'(allow file-write* (regex #"^{git}/{rotfiler}$"))',
        f'(allow file-write* (regex #"^{egen}/.+$"))',
        f'(deny file-write* (regex #"^{git}/worktrees/[^/]+/{pekare}$"))',
    ]


def _skydda_worktreens_git(session: Session) -> list[str]:
    """Worktreens pekare till gits data, och förbud mot egna repon inne i worktreen.

    Ett repo i en underkatalog som läggs in som undermodul får sin konfiguration läst av
    `git status` i worktreen. Prövat 2026-12-13: git körde då ett kommando ur den.
    """
    worktree = bokstavligt(kontrollera_sokvag(session.worktree))
    return [
        _skrivskydda_sokvagen(f"{session.worktree}/.git"),
        f'(deny file-write* (regex #"^{worktree}/(.+/)?\\.git(/.*)?$"))',
    ]


def skyddade_kataloger() -> tuple[str, ...]:
    return agentskyddat.skyddade_kataloger(PROJEKT)


def skyddade_filer() -> tuple[str, ...]:
    return agentskyddat.skyddade_filer(PROJEKT)


def _skydda_overkatalogerna(session: Session) -> list[str]:
    """Worktreens rot och katalogerna ovanför det skyddade, utan innehållet i dem."""
    over = [f"{session.worktree}/{namn}" for namn in agentskyddat.overkataloger(PROJEKT)]
    return [_skrivskydda_sokvagen(sokvag) for sokvag in (session.worktree, *over)]


def skrivskydd(session: Session) -> list[str]:
    """Seatbelt-regler som gör skydden och Homebrew läsbara men inte skrivbara, och som håller
    kvar katalogerna ovanför skydden. Reglerna för gits data står sist, se `skydda_git`."""
    kataloger = [f"{session.worktree}/{namn}" for namn in skyddade_kataloger()]
    filer = [f"{session.worktree}/{namn}" for namn in skyddade_filer()]
    return [
        _skrivskydda_katalog(HOMEBREW),
        *(_skrivskydda_katalog(katalog) for katalog in kataloger),
        *(_skrivskydda_sokvagen(fil) for fil in filer),
        *_skydda_overkatalogerna(session),
        *_skydda_worktreens_git(session),
        *skydda_git(session),
    ]


def github_anrop() -> list[dict[str, str]]:
    """De anrop till GitHubs API som får appens token. Allt annat skickas utan token."""
    repo = f"/repos/{PROJEKT.repo}"
    return [
        {"method": "GET", "path": "/**"},
        {"method": "POST", "path": f"{repo}/pulls"},
        {"method": "PATCH", "path": f"{repo}/pulls/*"},
        {"method": "POST", "path": f"{repo}/issues"},
        {"method": "PATCH", "path": f"{repo}/issues/*"},
        {"method": "POST", "path": f"{repo}/issues/*/comments"},
        {"method": "POST", "path": f"{repo}/issues/*/labels"},
    ]


def _lasbart(session: Session) -> list[str]:
    extra = [CODESCENE_CACHE] if session.codescene_token else []
    return [session.klon, *extra]


def _vardar(session: Session) -> list[str]:
    extra = [CODESCENE_VARD] if session.codescene_token else []
    return [*KARNANS_VARDAR, *PROJEKT.vardar, *extra]


def _natverk(session: Session) -> dict[str, object]:
    return {
        "network_profile": None,
        "allow_domain": _vardar(session),
        "credentials": ["github_api", "github_git", "anthropic"],
        "custom_credentials": {
            "github_api": {
                "upstream": "https://api.github.com",
                "credential_key": "cmd://github",
                "env_var": "GH_TOKEN",
                "inject_header": "Authorization",
                "credential_format": "token {}",
                "endpoint_rules": github_anrop(),
            },
            "github_git": {
                "upstream": "https://github.com",
                "credential_key": "cmd://github_git",
                "env_var": "AGENT_GIT_TOKEN",
                "inject_mode": "basic_auth",
            },
            "anthropic": {
                "upstream": "https://api.anthropic.com",
                "credential_key": kontrollera_plats(session.claude_token),
                "env_var": "CLAUDE_CODE_OAUTH_TOKEN",
                "inject_header": "Authorization",
                "credential_format": "Bearer {}",
            },
        },
    }


def _hamtning(session: Session) -> dict[str, object]:
    """Token hämtas av skriptet i klonen, aldrig av en kopia i worktreen."""
    skriptfil = f"{session.klon}/scripts/agenttoken.py"
    installningar = {"timeout_secs": HAMTNING_TIDSGRANS, "cache_ttl_secs": HAMTNING_SPARAS}
    tolken = (agentprojekt.fasta_tolken(), *PYTHONFLAGGOR)
    return {
        "github": {"command": [*tolken, skriptfil], **installningar},
        "github_git": {"command": [*tolken, skriptfil, "--git"], **installningar},
    }


def _codescene_miljo(session: Session) -> dict[str, str]:
    """Egen katalog, så att ägarens inloggning hos CodeScene inte behövs i sandlådan."""
    if not session.codescene_token:
        return {}
    return {
        "CS_CONFIG_DIR": f"{session.hem}/codescene",
        "CS_ENABLED_TOOLS": ",".join(CODESCENE_VERKTYG),
        "CS_DISABLE_TRACKING": "1",
    }


def _miljo(session: Session) -> dict[str, object]:
    hem = session.hem
    return {
        "allow_vars": list(TILLATNA_VARIABLER),
        "set_vars": {
            **_codescene_miljo(session),
            # Katalogen är sessionens egen: inställningar, hooks och minne följer inte med.
            "CLAUDE_CONFIG_DIR": f"{hem}/claude",
            "GH_CONFIG_DIR": f"{hem}/gh",
            "GIT_CONFIG_GLOBAL": kontrollera_gitconfig(session),
            "GIT_CONFIG_NOSYSTEM": "1",
            "UV_CACHE_DIR": f"{hem}/uv-cache",
            "npm_config_cache": f"{hem}/npm-cache",
            "JSII_RUNTIME_PACKAGE_CACHE_ROOT": f"{hem}/jsii-cache",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "DISABLE_AUTOUPDATER": "1",
        },
    }


def profil(session: Session) -> dict[str, object]:
    for sokvag in (session.worktree, session.gitdir, session.klon, session.hem):
        kontrollera_sokvag(sokvag)
    resultat: dict[str, object] = {
        "meta": {
            "name": f"{PROJEKT.namn}-agent",
            "description": f"Autonom agentsession för {PROJEKT.repo}",
        },
        "extends": PROJEKT.nono_bas,
        "groups": {"include": list(PROJEKT.nono_grupper)},
        "workdir": {"access": "readwrite"},
        "filesystem": {
            "allow": [session.gitdir, session.hem],
            "read": _lasbart(session),
            "read_file": [kontrollera_gitconfig(session)],
        },
        "unsafe_macos_seatbelt_rules": skrivskydd(session),
        "network": _natverk(session),
        "credential_capture": _hamtning(session),
        "environment": _miljo(session),
    }
    if session.codescene_token:
        # CodeScene-MCP:n läser sin token ur miljön, så den syns i sandlådan (beslut R6).
        resultat["env_credentials"] = {
            kontrollera_plats(session.codescene_token): "CS_ACCESS_TOKEN"
        }
    return resultat


def las_argument(argument: list[str]) -> Session:
    tolk = argparse.ArgumentParser(description="Skapar nono-profilen för en autonom session.")
    for flagga in ARGUMENT:
        tolk.add_argument(f"--{flagga}", required=True)
    tolk.add_argument("--codescene-token", default="")
    val = tolk.parse_args(argument)
    return Session(
        worktree=val.worktree,
        gitdir=val.gitdir,
        egen_gitdata=val.egen_gitdata,
        gitconfig=val.gitconfig,
        klon=val.klon,
        hem=val.hem,
        claude_token=val.claude_token,
        codescene_token=val.codescene_token,
    )


def main() -> int:
    try:
        print(json.dumps(profil(las_argument(sys.argv[1:])), ensure_ascii=False, indent=1))
    except (Profilfel, agentprojekt.Projektfel) as fel:
        print(f"agentprofil: {fel}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
