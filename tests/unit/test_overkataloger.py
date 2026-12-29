"""Katalogerna ovanför det skyddade: listan, hooken och profilen (beslut R6, issue #45).

En överkatalog har en skyddad fil eller katalog under sig, till exempel `config` när
`config/grindar.json` är skyddad. Själva katalogen ska stå kvar, men oskyddade filer i den går
att skapa, ändra, flytta och ta bort. Proven i en riktig sandlåda står i
test_overkataloger_i_sandladan.py.
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import agentprofil
import agentskydd as skript
import agentskyddat
from agentprojekt import Projekt
from exempelprojekt import EXEMPEL, byt_skyddet

TOMT = Projekt(namn="tomt", repo="Zappiamo-AB/tomt")
# En skyddad katalog som inte ligger direkt i roten, så att `infra` är en överkatalog.
PROJEKTET = dataclasses.replace(EXEMPEL, skyddade_kataloger=("infra/stackar",))

# För hand, oberoende av hur listan räknas fram. En ny post i kärnan i en ny katalog förs in här.
KARNANS_OVERKATALOGER = (
    ".specify",
    ".specify/memory",
    "config",
    "docs",
    "docs/matt",
    "scripts",
)
PROJEKTETS_OVERKATALOGER = ("docs/doman", "frontend", "infra")
ALLA_OVERKATALOGER = tuple(sorted((*KARNANS_OVERKATALOGER, *PROJEKTETS_OVERKATALOGER)))
MED_KONTRAKT = dataclasses.replace(TOMT, skyddade_filer=("specs/001-x/contracts/api.yaml",))
KARNANS_POSTER = (*agentskyddat.KARNANS_FILER, *agentskyddat.KARNANS_KATALOGER)
POSTER_I_EN_KATALOG = tuple(post for post in KARNANS_POSTER if "/" in post)

WORKTREE = "/Users/agare/orca/exempel/gren"
GITDIR = "/Users/agare/repon/exempel/.git"


@pytest.fixture(autouse=True)
def projektets_skydd(monkeypatch: pytest.MonkeyPatch) -> None:
    byt_skyddet(monkeypatch, PROJEKTET)


@pytest.fixture
def projekt(tmp_path: Path) -> Path:
    """En worktree med överkatalogerna och några oskyddade kataloger."""
    rot = tmp_path.resolve() / "worktree"
    for katalog in (*ALLA_OVERKATALOGER, "specs/001-webbplats", ".github/workflows", "src", "dist"):
        (rot / katalog).mkdir(parents=True, exist_ok=True)
    return rot


def _bash(kommando: str, projekt: Path) -> str | None:
    session = skript.Session(projekt=projekt, katalog=projekt, tiden_ar_slut=False)
    anrop = {"tool_name": "Bash", "tool_input": {"command": kommando}}
    return skript.skal_att_neka_anrop(anrop, session)


def _regler() -> list[str]:
    return agentprofil.skrivskydd(
        agentprofil.Session(
            worktree=WORKTREE,
            gitdir=GITDIR,
            egen_gitdata=f"{GITDIR}/worktrees/gren",
            gitconfig="/Users/agare/delat/gitconfig",
            klon="/Users/agare/regler",
            hem="/Users/agare/hem/session",
            claude_token="op://valv/claude/credential",
            codescene_token="",
        )
    )


def _forbud(sokvag: str) -> str:
    return f'(deny file-write* (literal "{sokvag}"))'


# --- Listan ----------------------------------------------------------------------------------


def test_karnans_overkataloger_ar_de_i_handlistan() -> None:
    assert agentskyddat.overkataloger(TOMT) == KARNANS_OVERKATALOGER


def test_projektets_filer_och_kataloger_ger_ocksa_overkataloger() -> None:
    assert agentskyddat.overkataloger(PROJEKTET) == ALLA_OVERKATALOGER


@pytest.mark.parametrize("post", POSTER_I_EN_KATALOG)
def test_varje_post_i_karnan_har_sin_katalog_bland_overkatalogerna(post: str) -> None:
    assert post.rpartition("/")[0] in agentskyddat.overkataloger(TOMT)


def test_alla_nivaer_ovanfor_en_skyddad_katalog_raknas() -> None:
    projektet = dataclasses.replace(TOMT, skyddade_kataloger=("moln/miljo/prod",))
    assert {"moln", "moln/miljo"} <= set(agentskyddat.overkataloger(projektet))


def test_overkatalogerna_har_skiftlaget_som_i_installningen() -> None:
    projektet = dataclasses.replace(TOMT, skyddade_filer=("Sources/App/Regler.swift",))
    assert {"Sources", "Sources/App"} <= set(agentskyddat.overkataloger(projektet))


@pytest.mark.parametrize("katalog", [".", "", "specs"])
def test_roten_och_specs_star_inte_i_listan(katalog: str) -> None:
    assert katalog not in agentskyddat.overkataloger(PROJEKTET)


def test_specs_star_i_listan_nar_projektet_skyddar_nagot_dar() -> None:
    kontraktets = {"specs", "specs/001-x", "specs/001-x/contracts"}
    assert kontraktets <= set(agentskyddat.overkataloger(MED_KONTRAKT))


@pytest.mark.parametrize("katalog", [*ALLA_OVERKATALOGER, "specs", "specs/001-webbplats"])
def test_hookens_monster_tacker_overkatalogerna(katalog: str) -> None:
    _, har_skyddat = skript.skyddade_monster(PROJEKTET)
    assert har_skyddat.fullmatch(katalog)


def test_monstren_skiljer_en_skyddad_katalog_fran_katalogen_ovanfor() -> None:
    skyddat, har_skyddat = agentskyddat.skyddade_monster(PROJEKTET)
    assert skyddat.fullmatch("infra/stackar/sajt.py")
    assert not skyddat.fullmatch("infra")
    assert har_skyddat.fullmatch("infra")


@pytest.mark.parametrize(
    ("katalog", "gruppen"),
    [("specs/001-webbplats", "specs/001-webbplats"), ("specs", None), ("config", None)],
)
def test_gruppen_spec_ar_ett_namn_direkt_i_specs(katalog: str, gruppen: str | None) -> None:
    traff = skript.HAR_SKYDDAT.fullmatch(katalog)
    assert traff is not None
    assert traff["spec"] == gruppen


# --- Posterna ---------------------------------------------------------------------------------
#
# Samma innehåll som i mönstren, skrivet med jokertecken. `**` går över `/`, och den tomma texten
# är worktreens rot.


def test_de_skyddade_posterna_ar_specarna_karnan_och_projektets_tillagg() -> None:
    kataloger = (*agentskyddat.KARNANS_KATALOGER, "infra/stackar")
    vantade = {
        "specs/*/spec.md",
        *agentskyddat.KARNANS_FILER,
        *EXEMPEL.skyddade_filer,
        *kataloger,
        *(f"{katalog}/**" for katalog in kataloger),
    }
    assert set(agentskyddat.skyddade_poster(PROJEKTET)) == vantade


def test_overkatalogernas_poster_ar_roten_specs_och_overkatalogerna() -> None:
    vantade = {"", "specs", "specs/*", *ALLA_OVERKATALOGER}
    assert set(agentskyddat.overkatalogernas_poster(PROJEKTET)) == vantade


def test_hookens_poster_raknas_ur_projektets_installning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()  # hookens egna värden, inte exempelprojektets
    projektet = agentskyddat.PROJEKT
    assert skript.SKYDDADE_POSTER == agentskyddat.skyddade_poster(projektet)
    assert skript.OVERKATALOGERNAS_POSTER == agentskyddat.overkatalogernas_poster(projektet)


# --- Profilen --------------------------------------------------------------------------------


@pytest.mark.parametrize("katalog", ALLA_OVERKATALOGER)
def test_profilen_nekar_skrivning_av_overkatalogen_sjalv(katalog: str) -> None:
    assert _forbud(f"{WORKTREE}/{katalog}") in _regler()


def test_profilen_nekar_skrivning_av_worktreens_rot() -> None:
    assert _forbud(WORKTREE) in _regler()


def test_profilen_nekar_skrivning_av_specs_nar_projektet_skyddar_nagot_dar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agentprofil, "PROJEKT", MED_KONTRAKT)
    assert _forbud(f"{WORKTREE}/specs") in _regler()


@pytest.mark.parametrize("sokvag", [WORKTREE, *(f"{WORKTREE}/{k}" for k in ALLA_OVERKATALOGER)])
def test_profilen_nekar_inte_allt_under_en_overkatalog(sokvag: str) -> None:
    assert f'(deny file-write* (subpath "{sokvag}"))' not in _regler()


# --- Hooken nekar ----------------------------------------------------------------------------

FLYTTAR_ELLER_TAR_BORT = (
    "mv {} dist/flyttad",
    "rm -rf {}",
    "git mv {} dist/flyttad",
    "git rm -r {}",
)


@pytest.mark.parametrize("mall", FLYTTAR_ELLER_TAR_BORT)
@pytest.mark.parametrize("katalog", [*ALLA_OVERKATALOGER, "specs", "specs/001-webbplats"])
def test_hooken_nekar_att_en_overkatalog_flyttas_eller_tas_bort(
    katalog: str, mall: str, projekt: Path
) -> None:
    assert _bash(mall.format(katalog), projekt) is not None


@pytest.mark.parametrize(
    "kommando",
    [
        "mv config dist/config",
        "mv config/ dist/config",
        "mv ./config dist/config",
        "mv CONFIG dist/config",
        "mv src/a.py config dist/",
        "mv -t dist config",
        "mv -S .bak config dist/config",
        "cd docs && rm -r matt",
        "cd docs && mv matt ../dist/matt",
        "git -C docs rm -r matt",
        "git -C docs mv matt doman/matt",
        "git rm -r .",
        "mv . ../x",
    ],
)
def test_hooken_nekar_overkatalogen_hur_den_an_skrivs(kommando: str, projekt: Path) -> None:
    assert _bash(kommando, projekt) is not None


@pytest.mark.parametrize(
    "kommando",
    [
        "mv src/Makefile .",
        "mv src/prisregler.toml config/",
        "mv src/config .",
        "mv src/memory .specify/",
        "mv src/a.py src/config .",
        "mv src/specs .",
        "mv src/001-webbplats specs/",
        "cp src/Makefile .",
        "cp -r src/config .",
        "cp -r src/matt docs/",
        "cp -r src/001-webbplats specs",
        "ln -s ../src/Makefile .",
        "ln -s src/config .",
        "ln -s src/config",
        "ln -s ../src/matt docs/",
        "mv src/config . 2>/dev/null",
        "git mv src/config .",
        "cp -t . src/config",
        "mv -t . src/config",
    ],
)
def test_hooken_nekar_nar_kallans_namn_i_malkatalogen_ar_skyddat(
    kommando: str, projekt: Path
) -> None:
    skal = _bash(kommando, projekt)
    assert skal is not None
    assert "fråga ägaren" in skal


@pytest.mark.parametrize(
    "kommando",
    [
        "mv config dist/config",
        "rm -rf config",
        "git mv config dist/config",
        "git rm -r config",
        "cp -r src/config .",
    ],
)
def test_skalet_sager_varfor_och_vad_agenten_ska_gora(kommando: str, projekt: Path) -> None:
    skal = _bash(kommando, projekt)
    assert skal is not None
    assert "config" in skal
    assert "skyddade filer under sig" in skal
    assert "enskilda filer" in skal
    assert "fråga ägaren" in skal


@pytest.mark.parametrize(
    "kommando",
    [
        "rm config/prisregler.toml",
        "cp src/x .claude/a 2>&1",
        "find src -name x -exec cp {} .claude/ \\;",
        "find src -name x -exec cp {} .claude/ \\; 2>/dev/null",
        "find src -name x -exec cp {} .claude/ \\; -print",
        "find src -name x -exec cp {} .claude/ + 2>/dev/null",
        "find src -exec cp + .claude/ \\;",
        "find src -exec cp + -f .claude/ \\;",
        "find src -exec cp {} dist/ \\; -fprint .claude/x",
    ],
)
def test_det_skyddade_har_kvar_sitt_eget_skal(kommando: str, projekt: Path) -> None:
    skal = _bash(kommando, projekt)
    assert skal is not None
    assert "fråga ägaren" in skal
    assert "under sig" not in skal


# --- Hooken tillåter -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kommando",
    [
        "echo '{}' > .specify/feature.json",
        "mv .specify/feature.json.tmp .specify/feature.json",
        "touch scripts/nytt.py",
        "sed -i '' 's/a/b/' docs/drift.md",
        "mv scripts/a.py scripts/b.py",
        "mv config/egen.toml src/egen.toml",
        "rm docs/drift.md",
        "rm -r scripts/nytt",
        "mkdir -p docs/nytt scripts/nytt",
        "mv src/a.py scripts/",
        "mv src/a.py scripts",
        "cp src/a.toml config/",
        "ln -s ../src/a.md docs/",
        "cp -r config dist/config",
        "git mv src/a.py scripts/",
        "git mv docs/a.md docs/b.md",
        "git rm docs/drift.md",
        "mv src/plan.md specs/001-webbplats/",
        "rm -r specs/001-webbplats/checklists",
        "git add -A",
        "git add scripts config docs",
        'git commit -m "docs: ny text"',
        "git restore .",
        "mv src/a config/ 2>/dev/null",
        "cp src/a config/ 2>&1",
        "find src -name x -exec mv {} config/ \\;",
        "find src -name x -exec mv {} config/ \\; 2>/dev/null",
        "find src -name x -exec mv {} config/ \\; -print",
        "find src -name x -exec mv {} config/ + 2>/dev/null",
    ],
)
def test_hooken_tillater_arbete_i_en_overkatalog(kommando: str, projekt: Path) -> None:
    assert _bash(kommando, projekt) is None


# --- En annan version i git ------------------------------------------------------------------


@pytest.mark.parametrize(
    "kommando",
    [
        "git checkout main -- config",
        "git checkout HEAD~5 -- .",
        "git checkout main config",
        "git checkout abc123 -- src docs/",
        "git checkout main -- specs/001-webbplats",
        "git restore --source=HEAD~5 .specify",
        "git restore --source HEAD~5 config",
        "git restore -s main .",
        "git restore -smain config",
        "git restore --staged --source=main config",
        "git -C docs checkout main -- matt",
        "git reset main -- config",
        "git reset HEAD~1 config",
        "git reset main -- config/prisregler.toml",
        # Med `-p` eller sökvägarna i en fil gäller kommandot hela worktreen.
        "git checkout -p main",
        "git restore --patch --source=main",
        "git restore --source=main --pathspec-from-file=lista.txt",
        "git reset --pathspec-from-file=lista.txt main",
        # `-` är grenen som var utcheckad förut.
        "git checkout - -- config",
        "git restore -Wsmain config",
    ],
)
def test_en_overkatalog_hamtas_inte_fran_en_annan_version(kommando: str, projekt: Path) -> None:
    skal = _bash(kommando, projekt)
    assert skal is not None
    assert "fråga ägaren" in skal


@pytest.mark.parametrize(
    "kommando",
    [
        "git restore .",
        "git restore config",
        "git restore --staged config",
        "git restore --source=HEAD config",
        "git checkout -- config",
        "git checkout HEAD -- config",
        "git checkout main",
        "git checkout -b docs",
        "git checkout -b docs origin/main",
        "git checkout main -- src/a.py",
        "git checkout main -- docs/drift.md",
        "git restore --source=main src",
        "git reset",
        "git reset HEAD -- config",
        "git reset -- config",
        "git reset --soft HEAD~1",
        "git reset main -- src",
        "git restore --source=@ config",
        "git checkout @ -- config",
        "git reset -- src docs",
    ],
)
def test_head_och_oskyddade_sokvagar_i_git_gar(kommando: str, projekt: Path) -> None:
    assert _bash(kommando, projekt) is None


def test_skalet_sager_att_sokvagar_skrivs_efter_tva_streck(projekt: Path) -> None:
    """Utan `--` räknas det första av flera ord som en version."""
    skal = _bash("git reset src docs", projekt)
    assert skal is not None
    assert "efter `--`" in skal


# --- Filer och kataloger direkt i specs ------------------------------------------------------


@pytest.fixture
def med_filer_i_specs(projekt: Path) -> Path:
    """Vanliga filer i `specs/` och `src/`, och kataloger och en länk som kan bli en spec.

    Målet för en länk räknas från katalogen där länken ligger. `../a` i `specs/` är därför
    katalogen `a` i worktreen, och `../b` saknas, fast båda är filer räknat från worktreen.
    """
    for fil in ("specs/README.md", "specs/anteckning.md", "src/oversikt.md"):
        (projekt / fil).write_text("text\n", encoding="utf-8")
    for katalog in ("src/002-ny", "a"):
        (projekt / katalog).mkdir()
    (projekt / "src/lank").symlink_to("002-ny")
    for fil in ("a", "b"):
        (projekt.parent / fil).write_text("text\n", encoding="utf-8")
    return projekt


@pytest.mark.parametrize(
    "kommando",
    [
        "rm specs/README.md",
        "mv specs/anteckning.md docs/",
        "cp src/oversikt.md specs/",
        "mv src/oversikt.md specs/",
        "cp src/oversikt.md specs/README.md",
        "mv src/oversikt.md specs/README.md",
    ],
)
def test_en_vanlig_fil_direkt_i_specs_ar_ingen_overkatalog(
    kommando: str, med_filer_i_specs: Path
) -> None:
    assert _bash(kommando, med_filer_i_specs) is None


@pytest.mark.parametrize(
    "kommando",
    [
        "rm -r specs/001-webbplats",
        "cp -r src/002-ny specs",
        "mv src/002-ny specs/",
        "mv src/lank specs/",
        "ln -s ../a specs/",
        "ln -s ../b specs/",
        "cp -r src/001-webbplats specs",
        "mv src/001-webbplats specs/",
        "mv src/finns-inte specs/",
        "rm -r specs/finns-inte",
    ],
)
def test_en_katalog_eller_en_okand_sokvag_direkt_i_specs_nekas(
    kommando: str, med_filer_i_specs: Path
) -> None:
    skal = _bash(kommando, med_filer_i_specs)
    assert skal is not None
    assert "skyddade filer under sig" in skal


# --- Målet är en överkatalog som inte finns på disk ------------------------------------------


@pytest.fixture
def utan_config(projekt: Path) -> Path:
    """En worktree där överkatalogen `config` inte finns på disk, men `src/config` gör det."""
    (projekt / "config").rmdir()
    (projekt / "src/config").mkdir()
    (projekt / "src/a.toml").write_text("a = 1\n", encoding="utf-8")
    return projekt


def _kontrollera_att_agaren_ska_fragas(skal: str | None) -> None:
    assert skal is not None
    assert "fråga ägaren" in skal


def _kontrollera_skalet_for_overkatalogen(skal: str | None) -> None:
    assert skal is not None
    assert "skyddade filer under sig" in skal
    assert "fråga ägaren" in skal


@pytest.mark.parametrize(
    "kommando",
    [
        "mv src/002-ny specs/002-ny",
        "cp -r src/002-ny specs/002-ny",
        "git mv src/002-ny specs/002-ny",
        "ln -s ../src/002-ny specs/002-ny",
        "ln -s ../a specs/ny",
        "ln -s ../src/oversikt.md specs/ny.md",
        "cp -r src/. specs/002-ny",
        "mv src/finns-inte specs/002-ny",
        "mv src/lank specs/002-ny",
        "cd specs && mv ../src/002-ny 002-ny",
        "git -C specs mv ../src/002-ny 002-ny",
        "mv src/002-ny specs/002-ny 2>/dev/null",
        "ln -sf ../a specs/README.md",
        "mv src/002-ny specs/README.md",
    ],
)
def test_malet_far_inte_bli_en_ny_katalog_direkt_i_specs(
    kommando: str, med_filer_i_specs: Path
) -> None:
    _kontrollera_skalet_for_overkatalogen(_bash(kommando, med_filer_i_specs))


@pytest.mark.parametrize(
    "kommando",
    [
        "mv src/config config",
        "cp -r src/config config",
        "ln -s src/config config",
        "git mv src/config config",
        "mv src/config ./config/",
        "cp src/a.toml config",
    ],
)
def test_malet_far_inte_bli_en_overkatalog_som_saknas_pa_disk(
    kommando: str, utan_config: Path
) -> None:
    _kontrollera_skalet_for_overkatalogen(_bash(kommando, utan_config))


@pytest.mark.parametrize(
    "kommando",
    [
        "mv src/oversikt.md specs/ny.md",
        "cp src/oversikt.md specs/ny.md",
        "mv specs/anteckning.md specs/anteckning2.md",
        "mv src/oversikt.md specs/001-webbplats",
        "mv src/002-ny src/003-ny",
        "cp -r src/002-ny docs/nytt",
    ],
)
def test_malet_far_vara_en_ny_fil_i_specs_eller_en_vanlig_ny_katalog(
    kommando: str, med_filer_i_specs: Path
) -> None:
    assert _bash(kommando, med_filer_i_specs) is None


# --- Målet efter `cd` och `;` ----------------------------------------------------------------
#
# Efter `;` kan kommandot stå i katalogen före eller efter `cd`, och målet prövas från båda.


@pytest.mark.parametrize(
    "kommando",
    [
        "cd src; mv a.py ../scripts/",
        "cd src\nmv a.py ../scripts/",
        "cd docs; cp a.md matt/",
    ],
)
def test_en_overkatalog_som_finns_far_vara_malet_efter_cd(kommando: str, projekt: Path) -> None:
    assert _bash(kommando, projekt) is None


@pytest.mark.parametrize(
    "kommando",
    [
        "cd src; mv 002-ny ../specs/002-ny",
        "cd src\nmv 002-ny ../specs/002-ny",
        "cd src; cp -r 002-ny ../specs/002-ny",
        "cd src; mv 002-ny specs/002-ny",
        "cd src\nmv 002-ny specs/002-ny",
        "cd src; cp -r 002-ny specs/002-ny",
    ],
)
def test_malet_far_inte_bli_en_ny_katalog_i_specs_fran_nagon_av_katalogerna(
    kommando: str, med_filer_i_specs: Path
) -> None:
    _kontrollera_skalet_for_overkatalogen(_bash(kommando, med_filer_i_specs))


@pytest.mark.parametrize(
    ("kommando", "finns", "saknas"),
    [
        ("cd src; mv a.toml config", "src/config", "config"),
        ("cd specs; mv ../src/config src", "src", "specs/src"),
    ],
)
def test_malet_nekas_nar_det_bara_finns_fran_den_ena_katalogen(
    kommando: str, finns: str, saknas: str, utan_config: Path
) -> None:
    assert (utan_config / finns).is_dir()
    assert not (utan_config / saknas).exists()
    _kontrollera_skalet_for_overkatalogen(_bash(kommando, utan_config))


# --- Innehållet i en katalog -----------------------------------------------------------------
#
# En källa som slutar på `/`, `.` eller `..` är innehållet i katalogen. Regeln beror varken på
# plattformen eller på vad källan innehåller. Innehållet kan ha vilka namn som helst, så skälet
# får gälla en skyddad fil i målet eller målet självt.


@pytest.mark.parametrize(
    "kommando",
    [
        "cp -r src/. scripts",
        "cp -r src/. specs/001-webbplats",
        "cp -r src/. .",
        "cp -r src/ scripts",
        "cp -r . scripts",
        "cp -r src/nytt/.. scripts",
        "cp -r src/a.py src/. scripts",
        "cd src; cp -r . ../scripts",
        "cd src && cp -r . ../scripts",
        "find src -type d -exec cp -r {}/. scripts \\;",
    ],
)
def test_innehallet_i_en_katalog_far_inte_kopieras_till_en_overkatalog(
    kommando: str, projekt: Path
) -> None:
    _kontrollera_att_agaren_ska_fragas(_bash(kommando, projekt))


@pytest.mark.parametrize(
    "kommando",
    [
        "cp -r src/. dist",
        "cp -r src/. docs/nytt",
        "cp -r config/. dist",
        "cd src; cp -r . ../dist",
        "mv src/nytt/ scripts/",
    ],
)
def test_innehallet_i_en_katalog_far_kopieras_till_en_vanlig_katalog(
    kommando: str, projekt: Path
) -> None:
    assert _bash(kommando, projekt) is None


# --- Flaggor som gör målet till källans nya namn ---------------------------------------------


@pytest.mark.parametrize(
    "kommando",
    [
        "mv -T src/nytt scripts",
        "mv -fT src/nytt specs/001-webbplats",
        "mv --no-target-directory src/nytt scripts",
        "mv --no-t src/nytt scripts",
        "mv -h src/nytt scripts",
        "cp -RT src/nytt scripts",
        "cp -r --no-target-directory src/nytt .",
        "cp -r --no-t src/nytt scripts",
        "ln -sfT ../src/nytt docs/matt",
        "ln -s --no-target-directory ../src/nytt docs/matt",
        "ln -sfh ../src/nytt docs/matt",
        "ln -sfn ../src/nytt docs/matt",
        "ln -sfn ../src/a.md docs/",
        "ln -sF ../src/nytt docs/matt",
        "ln -sf --no-dereference ../src/nytt docs/matt",
        "ln -sf --no-d ../src/nytt docs/matt",
        "cd src; mv -T nytt ../scripts",
        "cd docs && ln -sfn ../src/nytt matt",
        "find src -type d -exec mv -T {} scripts \\;",
        # Med `-S` går målet inte att peka ut, och då prövas alla argument.
        "mv -T -S .bak src/nytt scripts",
        # Utan mål är det nya namnet källans namn i katalogen som kommandot står i.
        "ln -sfn src/config",
    ],
)
def test_en_overkatalog_som_finns_far_inte_vara_kallans_nya_namn(
    kommando: str, projekt: Path
) -> None:
    _kontrollera_skalet_for_overkatalogen(_bash(kommando, projekt))


@pytest.mark.parametrize(
    "kommando",
    [
        "mv -T src/a.py scripts/b.py",
        "ln -s ../src/a.md docs/",
        "ln -sfn ../src/a.md docs/b.md",
        "ln -sfn docs/a.md",
        "mv -n src/a.py scripts/",
        "mv --no-clobber src/a.py scripts/",
        "cp -n src/a.py scripts/",
        "cp --no-dereference src/a.py scripts/",
        "git mv -n src/a.py scripts/",
    ],
)
def test_flaggorna_hindrar_inte_en_vanlig_fil_i_en_overkatalog(
    kommando: str, projekt: Path
) -> None:
    assert _bash(kommando, projekt) is None


@pytest.fixture
def med_lankar(projekt: Path) -> Path:
    """Två överkataloger som är länkar till en vanlig katalog, och en länk till `scripts`."""
    (projekt / "src/vanlig").mkdir()
    (projekt / "docs/matt").rmdir()
    (projekt / "docs/matt").symlink_to("../src/vanlig")
    (projekt / "specs/001-x").symlink_to("../src/vanlig")
    (projekt / "src/skriptlank").symlink_to("../scripts")
    return projekt


@pytest.mark.parametrize(
    "kommando",
    [
        "ln -sfn ../src/nytt docs/matt",
        "mv -T src/nytt docs/matt",
        "mv -h src/nytt specs/001-x",
        "cp -RT src/nytt specs/001-x",
        "cd docs; ln -sfn ../src/nytt matt",
        "mv -T -S .bak src/nytt docs/matt",
        "cd docs && ln -sfn ../src/matt",
    ],
)
def test_en_lank_pa_overkatalogens_plats_far_inte_bytas_ut(kommando: str, med_lankar: Path) -> None:
    _kontrollera_skalet_for_overkatalogen(_bash(kommando, med_lankar))


def test_kallans_namn_i_malet_provas_ocksa_med_flaggorna(med_lankar: Path) -> None:
    skal = _bash("ln -sfn ../src/agentskydd.py src/skriptlank", med_lankar)
    assert skal is not None
    assert "fråga ägaren" in skal


@pytest.mark.parametrize("kommando", ["ln -sfn src/x Makefile", "mv -T src/ny Makefile"])
def test_en_lank_pa_en_skyddad_fils_plats_far_inte_bytas_ut(kommando: str, projekt: Path) -> None:
    """Platsen är skyddad, också när länken pekar på en oskyddad fil."""
    (projekt / "src/x").write_text("text\n", encoding="utf-8")
    (projekt / "Makefile").symlink_to("src/x")
    _kontrollera_att_agaren_ska_fragas(_bash(kommando, projekt))


# --- `install` prövas som `cp` ---------------------------------------------------------------
#
# Målet och källans namn i målet prövas. Med `-d` är alla argument kataloger som skapas.


@pytest.mark.parametrize(
    "kommando",
    [
        "install src/agentskydd.py scripts/",
        "install -m 644 src/Makefile .",
        "install -t scripts src/agentskydd.py",
        "install src/*.py scripts/",
        "cd src; install agentskydd.py ../scripts/",
        "find src -name x -exec install src/agentskydd.py scripts/ \\;",
        "install -d .claude/nytt",
    ],
)
def test_install_skriver_inte_nagot_skyddat(kommando: str, projekt: Path) -> None:
    _kontrollera_att_agaren_ska_fragas(_bash(kommando, projekt))


@pytest.mark.parametrize(
    "kommando",
    [
        "install src/a.py scripts/",
        "install -m 644 src/a.md docs/",
        "install src/a.py dist/",
        "install -d scripts/nytt docs/nytt",
        "install -d config",
    ],
)
def test_install_far_skriva_det_oskyddade_i_en_overkatalog(kommando: str, projekt: Path) -> None:
    assert _bash(kommando, projekt) is None


# --- Jokertecken i källan --------------------------------------------------------------------
#
# Källans namn i målet jämförs med det skyddade som mönster, utan att läsa disken. Filerna som
# finns i `src/texter` ändrar därför inte svaret. Fler mönster står i test_jokertecken.py.


@pytest.fixture
def med_texter(projekt: Path) -> Path:
    """En worktree där `src/texter` bara har filer med oskyddade namn."""
    (projekt / "src/texter").mkdir()
    for namn in ("a.md", "b.md"):
        (projekt / "src/texter" / namn).write_text("text\n", encoding="utf-8")
    return projekt


@pytest.mark.parametrize(
    "kommando",
    [
        "mv src/texter/* docs/",
        "git mv src/texter/*.md docs/",
        "cp src/texter/*.md specs/",
        "cp src/skript/agentskyd?.py scripts/",
        "cp src/skript/agent[a-z]kydd.py scripts/",
        "cp src/*/agent* scripts/",
        "git -C src mv skript/* ../scripts/",
        "git -C docs mv src/skript/* ../scripts/",
        "cd src && cp skript/* ../scripts/",
        "cd src; cp skript/* ../scripts/",
        "cd src; cp src/skript/* scripts/",
        "find src -name x -exec cp src/skript/* scripts/ \\;",
    ],
)
def test_ett_monster_som_kan_ge_ett_skyddat_namn_i_malet_nekas(
    kommando: str, med_texter: Path
) -> None:
    _kontrollera_att_agaren_ska_fragas(_bash(kommando, med_texter))


@pytest.mark.parametrize("kommando", ["mv Make* dist/", "cd src; mv ../conf* ../dist/"])
def test_ett_monster_som_kan_traffa_nagot_skyddat_flyttas_inte(
    kommando: str, projekt: Path
) -> None:
    _kontrollera_att_agaren_ska_fragas(_bash(kommando, projekt))


@pytest.mark.parametrize(
    "kommando",
    [
        "cp src/*.md docs/",
        "cp src/texter/*.md docs/",
        "cp Make* dist/",
        "cd src; cp texter/*.md ../docs/",
        "cp -r src/.* dist",
        "cp -r src/*/ dist",
        "cp -r src/.[a-z]* scripts/",
        "cp -r src/.[[:alpha:]]* dist",
    ],
)
def test_ett_monster_utan_skyddade_namn_far_anvandas(kommando: str, med_texter: Path) -> None:
    assert _bash(kommando, med_texter) is None


@pytest.mark.parametrize(
    "kommando",
    [
        "cp -r src/.* scripts",
        "cp -r src/.?* scripts",
        "cp -r src/*/ scripts",
        "cd src && cp -r .* ../scripts",
        "cp -r src/.[[:alpha:]]* scripts",
    ],
)
def test_ett_monster_for_innehallet_i_en_katalog_provas_som_innehallet(
    kommando: str, projekt: Path
) -> None:
    """Ett sista led som kan träffa `.` eller `..`, eller ett mönster som slutar på `/`. En
    teckenklass (`[:alpha:]`) räknas som vilket tecken som helst."""
    _kontrollera_att_agaren_ska_fragas(_bash(kommando, projekt))
