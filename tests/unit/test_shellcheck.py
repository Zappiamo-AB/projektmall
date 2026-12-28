"""Lint av skalskript med shellcheck (beslut R1 punkt 6, issue #30).

Samma rad kör shellcheck på två ställen: i ett steg i jobbet *Arbetssättets verktyg* och i
målet `lint` i Makefile-exemplet i `docs/grindar.md`. Proven läser raderna utan att köra dem.
De håller versionen lika, tillåter bara flaggan `--norc` och kontrollerar att varje skalskript
i git omfattas av båda.
"""

from __future__ import annotations

import glob
import re
import shlex
import subprocess
from pathlib import Path

import pytest
from test_ruff import (
    CI,
    GRINDAR,
    ROT,
    _lintmalet,
    _repots_filer,
    _skriv_filer,
    _verktygsjobbets_text,
)

CI_STEGET = "steget i Arbetssättets verktyg"
LINTMALET = "målet lint i docs/grindar.md"
STALLENA = (CI_STEGET, LINTMALET)

# Raden i beslutet, före flaggorna och filerna till shellcheck.
UV_RUN = ["uv", "run", "--no-project", "--with"]
EXAKT_KRAV = re.compile(r"shellcheck-py==(\d+(?:\.\d+)+)")
# Den enda flaggan i beslutet. Alla andra faller, eftersom shellcheck också läser hopskrivna
# och förkortade flaggor (`-xe SC2086`, `--excl=SC2086`), som en lista med förbud skulle missa.
FLAGGORNA = ["--norc"]
# Miljövariabeln som shellcheck läser extra flaggor ur.
FLAGGVARIABELN = "SHELLCHECK_OPTS"

# Skalen som provet gäller enligt beslutet, som filändelse och i shebang.
SKALEN = {"sh", "bash", "dash", "ksh"}
SPEC_KITS_KATALOG = ".specify"


# --- Läsa kommandona --------------------------------------------------------------------------


def _orden(raden: str) -> list[str]:
    """Orden på en kommandorad utan kommentaren, eller inga om raden inte nämner shellcheck."""
    return shlex.split(raden, comments=True) if "shellcheck" in raden else []


def _kommandona_i(text: str) -> list[list[str]]:
    """Raderna som kör shellcheck, var och en som en lista med ord."""
    raderna = text.replace("\\\n", " ").splitlines()
    return [orden for orden in map(_orden, raderna) if "shellcheck" in orden]


def shellcheckkommandona(rot: Path = ROT) -> dict[str, list[list[str]]]:
    """Kommandona som kör shellcheck på vart och ett av de två ställena."""
    return {
        CI_STEGET: _kommandona_i(_verktygsjobbets_text(rot)),
        LINTMALET: _kommandona_i(_lintmalet(rot)),
    }


def _argumenten(kommandot: list[str]) -> list[str]:
    """Orden efter `shellcheck`."""
    return kommandot[kommandot.index("shellcheck") + 1 :]


def _flaggorna(kommandot: list[str]) -> list[str]:
    return [ordet for ordet in _argumenten(kommandot) if ordet.startswith("-")]


def _filargumenten(kommandot: list[str]) -> list[str]:
    return [ordet for ordet in _argumenten(kommandot) if not ordet.startswith("-")]


# --- Skriva ställena i en temporär katalog ----------------------------------------------------


def _raden(version: str = "1.2.3.4", argumenten: str = "--norc agent/*.sh") -> str:
    return f"uv run --no-project --with shellcheck-py=={version} shellcheck {argumenten}"


def _skriv_stallena(rot: Path, ci: list[str], lint: list[str], jobbet: str = "verktyg") -> None:
    """CI-steget och målet lint med de här kommandoraderna."""
    ci_raderna = "".join(f"          {raden}\n" for raden in ["echo", *ci])
    lint_raderna = "".join(f"\t{raden}\n" for raden in lint)
    filerna = {
        CI: f"jobs:\n  {jobbet}:\n    steps:\n      - run: |\n{ci_raderna}",
        GRINDAR: f"## Makefile och CI\n\n```make\nlint:\n{lint_raderna}```\n",
    }
    _skriv_filer(rot, filerna)


# --- Versionen är exakt låst och densamma -----------------------------------------------------


def _versionen(kommandot: list[str]) -> str | None:
    """Versionen i `--with shellcheck-py==…`, eller None när den inte är exakt låst."""
    kravet = EXAKT_KRAV.fullmatch(" ".join(kommandot[len(UV_RUN) : len(UV_RUN) + 1]))
    return kravet.group(1) if kravet else None


def shellcheckversionerna(rot: Path = ROT) -> dict[str, set[str | None]]:
    """Versionerna på vart och ett av ställena."""
    return {
        stallet: {_versionen(kommandot) for kommandot in kommandona}
        for stallet, kommandona in shellcheckkommandona(rot).items()
    }


def _ar_last_och_lika(versionerna: dict[str, set[str | None]]) -> bool:
    """Varje ställe har en version, och det är samma exakta version på alla."""
    alla = set().union(*versionerna.values())
    return all(versionerna.values()) and len(alla) == 1 and None not in alla


def test_shellcheckversionen_ar_exakt_last_och_densamma_i_ci_och_makefile_exemplet() -> None:
    versionerna = shellcheckversionerna()
    assert _ar_last_och_lika(versionerna), versionerna


@pytest.mark.parametrize(
    ("ci", "lint", "lika"),
    [
        ([_raden()], [_raden()], True),
        ([_raden(), _raden()], [_raden()], True),
        ([_raden("1.2.3.5")], [_raden()], False),
        ([_raden()], [_raden("1.2.3.5")], False),
        ([_raden(), _raden("1.2.3.5")], [_raden()], False),
        ([_raden("1.2.*")], [_raden("1.2.*")], False),
        ([_raden().replace("==", ">=")], [_raden().replace("==", ">=")], False),
        ([_raden().replace("==1.2.3.4", "")], [_raden().replace("==1.2.3.4", "")], False),
        ([], [_raden()], False),
        ([_raden()], [], False),
        ([f"# {_raden()}"], [_raden()], False),
    ],
    ids=[
        "lika",
        "lika-pa-flera-rader",
        "ci-avviker",
        "makefile-avviker",
        "ci-tva-versioner",
        "jokertecken",
        "minst",
        "utan-version",
        "saknas-i-ci",
        "saknas-i-makefile",
        "bortkommenterad-i-ci",
    ],
)
def test_versionsprovet_faller_en_avvikande_version(
    tmp_path: Path, ci: list[str], lint: list[str], lika: bool
) -> None:
    """Med påhittade versioner i en temporär katalog."""
    _skriv_stallena(tmp_path, ci, lint)
    assert _ar_last_och_lika(shellcheckversionerna(tmp_path)) is lika


def test_versionsprovet_faller_ett_steg_i_ett_annat_jobb(tmp_path: Path) -> None:
    _skriv_stallena(tmp_path, [_raden()], [_raden()], jobbet="annat")
    assert not _ar_last_och_lika(shellcheckversionerna(tmp_path))


# --- Kommandona sänker inte kraven ------------------------------------------------------------


def _foljer_beslutet(kommandot: list[str]) -> bool:
    """Raden i beslutet: `uv run --no-project --with <kravet> shellcheck --norc <filerna>`."""
    borjan = kommandot[: len(UV_RUN)] + kommandot[len(UV_RUN) + 1 : len(UV_RUN) + 2]
    return borjan == [*UV_RUN, "shellcheck"] and _flaggorna(kommandot) == FLAGGORNA


def _har_bara_beslutets_kommandon(kommandona: list[list[str]]) -> bool:
    return bool(kommandona) and all(map(_foljer_beslutet, kommandona))


@pytest.mark.parametrize("stallet", STALLENA, ids=["ci", "makefile"])
def test_shellcheck_kors_med_norc_och_inga_andra_flaggor(stallet: str) -> None:
    kommandona = shellcheckkommandona()[stallet]
    assert _har_bara_beslutets_kommandon(kommandona), kommandona


@pytest.mark.parametrize("stallet", STALLENA, ids=["ci", "makefile"])
@pytest.mark.parametrize(
    ("raden", "foljer"),
    [
        (_raden(), True),
        (_raden(argumenten="--norc \\\n          agent/*.sh"), True),
        (_raden(argumenten="agent/*.sh"), False),
        (_raden(argumenten="--norc --exclude=SC2086 agent/*.sh"), False),
        (_raden(argumenten="--norc --excl=SC2086 agent/*.sh"), False),
        (_raden(argumenten="--norc -e SC2086 agent/*.sh"), False),
        (_raden(argumenten="--norc -xe SC2086 agent/*.sh"), False),
        (_raden(argumenten="--norc agent/*.sh -eSC2086"), False),
        (_raden(argumenten="--norc --include=SC2086 agent/*.sh"), False),
        (_raden(argumenten="--norc -i SC2086 agent/*.sh"), False),
        (_raden(argumenten="--norc --severity=error agent/*.sh"), False),
        (_raden(argumenten="--norc -S error agent/*.sh"), False),
        (_raden(argumenten="--norc --rcfile=annan agent/*.sh"), False),
        (_raden(argumenten="--norc --extended-analysis=false agent/*.sh"), False),
        (f"{FLAGGVARIABELN}='-e SC2086' {_raden()}", False),
        (f"-{_raden()}", False),
        ("echo", False),
    ],
    ids=[
        "beslutet",
        "beslutet-pa-tva-rader",
        "utan-norc",
        "exclude",
        "exclude-forkortad",
        "exclude-kortform",
        "exclude-hopskriven",
        "exclude-efter-filerna",
        "include",
        "include-kortform",
        "severity",
        "severity-kortform",
        "rcfile",
        "extended-analysis",
        "miljovariabeln-pa-raden",
        "felet-ignoreras-av-make",
        "utan-shellcheck",
    ],
)
def test_flaggprovet_faller_ett_kommando_med_sankta_krav(
    tmp_path: Path, stallet: str, raden: str, foljer: bool
) -> None:
    """Med raden på det ena stället och beslutets rad på det andra."""
    raderna = dict.fromkeys(STALLENA, _raden()) | {stallet: raden}
    _skriv_stallena(tmp_path, [raderna[CI_STEGET]], [raderna[LINTMALET]])
    assert _har_bara_beslutets_kommandon(shellcheckkommandona(tmp_path)[stallet]) is foljer


def _satter_flaggvariabeln(rot: Path = ROT) -> list[str]:
    """Filerna där miljövariabeln med extra flaggor nämns, i CI-flödet och i make-blocken."""
    make_blocken = re.findall(r"```make\n.*?```", (rot / GRINDAR).read_text("utf-8"), re.DOTALL)
    texterna = {CI: (rot / CI).read_text("utf-8"), GRINDAR: "".join(make_blocken)}
    return [str(filen) for filen, texten in texterna.items() if FLAGGVARIABELN in texten]


def test_ingen_miljovariabel_ger_shellcheck_extra_flaggor() -> None:
    assert _satter_flaggvariabeln() == []


@pytest.mark.parametrize(
    ("ci_env", "make_raden", "filerna"),
    [
        ("", "", []),
        (f"env:\n  {FLAGGVARIABELN}: -e SC2086\n", "", [str(CI)]),
        ("", f"export {FLAGGVARIABELN} = -e SC2086\n", [str(GRINDAR)]),
    ],
    ids=["ingen", "i-ci", "i-makefile"],
)
def test_miljoprovet_faller_extra_flaggor(
    tmp_path: Path, ci_env: str, make_raden: str, filerna: list[str]
) -> None:
    texterna = {
        CI: f"{ci_env}jobs: {{}}\n",
        GRINDAR: f"{FLAGGVARIABELN} i löptext\n\n```make\n{make_raden}lint:\n```\n",
    }
    _skriv_filer(tmp_path, texterna)
    assert _satter_flaggvariabeln(tmp_path) == filerna


# --- Varje skalskript i git omfattas ----------------------------------------------------------


def _tolken(forsta_raden: str) -> str:
    """Tolkens namn i en shebang, också genom env, eller en tom sträng."""
    if not forsta_raden.startswith("#!"):
        return ""
    namnen = [Path(ordet).name for ordet in forsta_raden[2:].split() if not ordet.startswith("-")]
    return next((namnet for namnet in namnen if namnet != "env"), "")


def _har_skalets_shebang(filen: Path) -> bool:
    with filen.open("rb") as innehallet:
        forsta_raden = innehallet.readline()
    return _tolken(forsta_raden.decode("utf-8", errors="replace")) in SKALEN


def _ar_skalskript(filen: Path, rot: Path) -> bool:
    """Med filändelse eller skalets shebang, utom Spec Kits egna i `.specify/`."""
    if filen.parts[0] == SPEC_KITS_KATALOG:
        return False
    return filen.suffix.lstrip(".") in SKALEN or _har_skalets_shebang(rot / filen)


def skalskripten(rot: Path = ROT) -> set[str]:
    return {str(filen) for filen in _repots_filer(rot) if _ar_skalskript(filen, rot)}


def _omfattade(kommandona: list[list[str]], rot: Path) -> set[str]:
    """Filerna som filargumenten pekar ut från repots rot, med jokertecken som i skalet."""
    monstren = [monstret for kommandot in kommandona for monstret in _filargumenten(kommandot)]
    traffarna = [glob.glob(monstret, root_dir=rot) for monstret in monstren]
    return {str(Path(filen)) for filerna in traffarna for filen in filerna}


def _utanfor(rot: Path = ROT) -> dict[str, set[str]]:
    """Skalskripten som kommandona på vart och ett av ställena inte omfattar."""
    return {
        stallet: skalskripten(rot) - _omfattade(kommandona, rot)
        for stallet, kommandona in shellcheckkommandona(rot).items()
    }


@pytest.mark.parametrize("stallet", STALLENA, ids=["ci", "makefile"])
def test_varje_skalskript_i_git_omfattas_av_shellcheck(stallet: str) -> None:
    assert _utanfor()[stallet] == set()


def _git_repo_med(rot: Path, skriptet: str, texten: str) -> None:
    """Ett temporärt git-repo med skriptet, som inte är committat, och agent/start.sh."""
    subprocess.run(["git", "init", "-q"], cwd=rot, check=True)
    _skriv_filer(rot, {Path("agent/start.sh"): "#!/bin/bash\n", Path(skriptet): texten})


@pytest.mark.parametrize(
    ("skriptet", "texten", "faller"),
    [
        ("agent/nytt.sh", "echo\n", False),
        ("agent/under/nytt.sh", "echo\n", True),
        ("scripts/nytt.sh", "echo\n", True),
        ("scripts/nytt.bash", "echo\n", True),
        ("agent/nytt", "#!/bin/sh\n", True),
        ("agent/nytt", "#!/usr/bin/env bash\n", True),
        ("agent/nytt", "#!/usr/bin/env -S bash -e\n", True),
        ("agent/nytt", "#! /bin/dash\n", True),
        ("agent/nytt", "#!/usr/bin/env python3\n", False),
        ("agent/nytt", "echo utan shebang\n", False),
        (".specify/scripts/bash/nytt.sh", "#!/bin/bash\n", False),
        ("scripts/.specify/nytt.sh", "#!/bin/bash\n", True),
    ],
    ids=[
        "omfattas",
        "i-en-underkatalog",
        "sh-i-en-annan-katalog",
        "bash-andelse",
        "shebang-utan-andelse",
        "shebang-med-env",
        "shebang-med-env-och-flagga",
        "shebang-med-mellanslag",
        "python",
        "ingen-shebang",
        "spec-kit",
        "specify-utanfor-roten",
    ],
)
def test_filprovet_faller_ett_skalskript_utanfor(
    tmp_path: Path, skriptet: str, texten: str, faller: bool
) -> None:
    _git_repo_med(tmp_path, skriptet, texten)
    _skriv_stallena(tmp_path, [_raden()], [_raden()])
    assert _utanfor(tmp_path) == dict.fromkeys(STALLENA, {skriptet} if faller else set())


@pytest.mark.parametrize("stallet", STALLENA, ids=["ci", "makefile"])
def test_filprovet_kraver_att_bada_kommandona_omfattar_skriptet(
    tmp_path: Path, stallet: str
) -> None:
    """Skriptet är tillagt på det ena stället men inte på det andra."""
    _git_repo_med(tmp_path, "scripts/nytt.sh", "echo\n")
    bada = _raden(argumenten="--norc agent/*.sh scripts/nytt.sh")
    raderna = dict.fromkeys(STALLENA, bada) | {stallet: _raden()}
    _skriv_stallena(tmp_path, [raderna[CI_STEGET]], [raderna[LINTMALET]])
    assert _utanfor(tmp_path) == dict.fromkeys(STALLENA, set()) | {stallet: {"scripts/nytt.sh"}}


# --- Filargumenten pekar på filer -------------------------------------------------------------


def _utan_fil(rot: Path = ROT) -> dict[str, list[str]]:
    """Orden efter `shellcheck` som varken är flaggor eller filer, som `||` och `true`."""
    return {
        stallet: [
            ordet
            for kommandot in kommandona
            for ordet in _filargumenten(kommandot)
            if not glob.glob(ordet, root_dir=rot)
        ]
        for stallet, kommandona in shellcheckkommandona(rot).items()
    }


def test_filargumenten_till_shellcheck_ar_filer_i_repot() -> None:
    assert _utan_fil() == {stallet: [] for stallet in STALLENA}


@pytest.mark.parametrize(
    ("slutet", "orden"),
    [("", []), (" || true", ["||", "true"]), (" borta/*.sh", ["borta/*.sh"])],
    ids=["bara-filer", "felet-ignoreras", "monster-utan-traff"],
)
def test_argumentprovet_faller_ord_som_inte_ar_filer(
    tmp_path: Path, slutet: str, orden: list[str]
) -> None:
    _skriv_filer(tmp_path, {Path("agent/start.sh"): "#!/bin/bash\n"})
    _skriv_stallena(tmp_path, [_raden() + slutet], [_raden() + slutet])
    assert _utan_fil(tmp_path) == dict.fromkeys(STALLENA, orden)
