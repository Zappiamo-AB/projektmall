"""Undantag från lint och formatering i kommentarer (beslut R1 punkt 5, issue #25).

Fynden från ruff rättas i koden. `test_ruff.py` fäller undantag i konfigurationen, och proven
här fäller undantag i kommentarer: för lint, för formatering och för importordningen. De läser
varje `.py`- och `.pyi`-fil i git och de nya som inte är ignorerade. Bara riktiga kommentarer
räknas, så strängar och docstrings får nämna undantagen. Provet har inget eget undantag.
"""

from __future__ import annotations

import re
import subprocess
import tokenize
from pathlib import Path

import pytest
from test_ruff import ROT, _repots_filer, _skriv_filer

PYTHONFILERNA = {".py", ".pyi"}
# Undantaget står direkt efter ett `#`, som också kan komma efter ett skäl i samma kommentar.
# Ruff godtar versaler i noqa och blanksteg runt kolonet i en del av formerna. Provet godtar
# varken versaler eller blanksteg som en väg runt någon av dem.
UNDANTAGET = re.compile(
    r"""\#\s*(?:
        (?:(?:ruff|flake8)\s*:\s*)?noqa(?![\w-])
        | ruff\s*:\s*(?:ignore|file-ignore|disable)(?![\w-])
        | fmt\s*:\s*(?:off|skip)(?![\w-])
        | yapf\s*:\s*disable(?![\w-])
        | (?:ruff\s*:\s*)?isort\s*:
    )""",
    re.IGNORECASE | re.VERBOSE,
)


def _kommentarerna(filen: Path) -> list[tuple[int, str]]:
    """Radnumret och texten för varje kommentar, utan strängar och docstrings."""
    with filen.open("rb") as innehallet:
        return [
            (token.start[0], token.string)
            for token in tokenize.tokenize(innehallet.readline)
            if token.type == tokenize.COMMENT
        ]


def _undantagen_i_filen(filen: Path, rot: Path) -> list[str]:
    return [
        f"{filen}:{raden}: {kommentaren}"
        for raden, kommentaren in _kommentarerna(rot / filen)
        if UNDANTAGET.search(kommentaren)
    ]


def undantagskommentarerna(rot: Path = ROT) -> list[str]:
    """Varje undantag i repots Pythonfiler, som `fil:rad: kommentaren`."""
    pythonfilerna = [filen for filen in _repots_filer(rot) if filen.suffix in PYTHONFILERNA]
    return [fyndet for filen in pythonfilerna for fyndet in _undantagen_i_filen(filen, rot)]


def test_koden_har_inga_undantag_i_kommentarer() -> None:
    fynden = undantagskommentarerna()
    assert not fynden, "Rätta koden i stället för att undanta den (R1 punkt 5):\n" + "\n".join(
        fynden
    )


# --- Motproven, i ett temporärt git-repo ------------------------------------------------------


@pytest.fixture
def repot(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


@pytest.mark.parametrize(
    "kommentaren",
    [
        "# noqa",
        "# noqa: F401",
        "# noqa: E501, F401",
        "# NOQA:F401",
        "#noqa",
        "# skäl # noqa: F401",
        "# noqa: F401 skäl",
        "# type: ignore # noqa",
        "# ruff: noqa",
        "# ruff: noqa: F401",
        "# ruff:noqa",
        "# flake8: noqa",
        "# flake8: noqa: F401",
        "# ruff: ignore",
        "# ruff: ignore[F401]",
        "# ruff:ignore[F401]",
        "# ruff : ignore[F401]",
        "# skäl # ruff: ignore[F401]",
        "# ruff: file-ignore",
        "# ruff: file-ignore[F401]",
        "# ruff: disable",
        "# ruff: disable[F401]",
        "# fmt: off",
        "# fmt:off",
        "# fmt: skip",
        "# fmt:skip",
        "# skäl # fmt: skip",
        "# fmt: skip # skäl",
        "# yapf: disable",
        "# yapf:disable",
        "# isort: skip_file",
        "# isort:skip_file",
        "# isort: skip",
        "# isort: off",
        "# isort: on",
        "# isort: split",
        "# ruff: isort: skip_file",
        "# ruff: isort: off",
    ],
)
def test_undantagsprovet_faller_kommentaren(repot: Path, kommentaren: str) -> None:
    """Fyndet anger filen, raden och hela kommentaren."""
    _skriv_filer(repot, {Path("src/ny.py"): f"x = 1\ny = 2  {kommentaren}\n"})
    assert undantagskommentarerna(repot) == [f"src/ny.py:2: {kommentaren}"]


@pytest.mark.parametrize(
    "texten",
    [
        'x = "# noqa"\n',
        'x = "a"  # vanlig kommentar\n',
        'def f():\n    """Text.\n\n    # fmt: off\n    """\n',
        'x = """\n# ruff: noqa\n# isort: off\n"""\n',
        'x = f"{1}# fmt: skip"\n',
        "# ruff formaterar koden\n",
        "# Reglerna för ruff: se ruff.toml\n",
        "# Beslutet förbjuder noqa och fmt i koden\n",
        "# noqa-kommentarer fälls av provet\n",
        "# isort ingår i ruff\n",
        "x = 1  # type: ignore\n",
        "x = 1  # pragma: no cover\n",
    ],
    ids=[
        "strang",
        "vanlig-kommentar",
        "docstring",
        "flerradig-strang",
        "f-strang",
        "namner-ruff",
        "namner-ruff-med-kolon",
        "namner-noqa-och-fmt",
        "ord-som-borjar-med-noqa",
        "namner-isort",
        "type-ignore",
        "pragma-no-cover",
    ],
)
def test_undantagsprovet_godtar_texten(repot: Path, texten: str) -> None:
    _skriv_filer(repot, {Path("src/ny.py"): texten})
    assert undantagskommentarerna(repot) == []


def test_undantagsprovet_anger_varje_fynd(repot: Path) -> None:
    filerna = {
        Path("a.py"): "# ruff: noqa\nx = 1\ny = 2  # fmt: skip\n",
        Path("src/b.py"): "# isort: off\n",
    }
    _skriv_filer(repot, filerna)
    assert sorted(undantagskommentarerna(repot)) == [
        "a.py:1: # ruff: noqa",
        "a.py:3: # fmt: skip",
        "src/b.py:1: # isort: off",
    ]


@pytest.mark.parametrize(
    ("filen", "faller"),
    [
        ("ny.py", True),
        ("ny.pyi", True),
        ("tests/unit/test_undantagskommentarer.py", True),
        ("ignorerad/ny.py", False),
        ("ny.md", False),
        ("ny.ipynb", False),
    ],
    ids=["py", "pyi", "provets-egen-fil", "ignorerad", "markdown", "notebook"],
)
def test_undantagsprovet_laser_pythonfilerna_som_inte_ar_ignorerade(
    repot: Path, filen: str, faller: bool
) -> None:
    """Filerna är nya och inte tillagda i git."""
    _skriv_filer(repot, {Path(".gitignore"): "ignorerad/\n", Path(filen): "# noqa\n"})
    assert undantagskommentarerna(repot) == ([f"{filen}:1: # noqa"] if faller else [])


def test_undantagsprovet_laser_filerna_i_git(repot: Path) -> None:
    """En fil i git läses också när `.gitignore` matchar den."""
    _skriv_filer(repot, {Path(".gitignore"): "ignorerad/\n", Path("ignorerad/a.py"): "# noqa\n"})
    subprocess.run(["git", "add", "--force", "ignorerad/a.py"], cwd=repot, check=True)
    assert undantagskommentarerna(repot) == ["ignorerad/a.py:1: # noqa"]
