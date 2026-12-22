"""Python-adaptrarna till grindarna: beroendena mellan kontexterna och de märkta testerna
(beslut R8)."""

from __future__ import annotations

import json
from pathlib import Path

from grindprojekt import kor_adapter, skriv

BOKNING = """
from typing import TYPE_CHECKING

from exempel.gemensamt import tid
from ..gemensamt.tid import nu
from . import regler

if TYPE_CHECKING:
    from exempel.mejl import Mejl
"""

MEJL = """
import exempel.bokning
from exempel import gemensamt
import typing

if typing.TYPE_CHECKING:
    import exempel.ingangar
else:
    from exempel.gemensamt import annat
"""

INGANGAR = """
from exempel.bokning import boka
from exempel.mejl import skicka
"""


def _paketet(rot: Path) -> None:
    skriv(rot, "src/exempel/__init__.py", "")
    skriv(rot, "src/exempel/bokning/__init__.py", BOKNING)
    skriv(rot, "src/exempel/bokning/regler.py", "import json\n")
    skriv(rot, "src/exempel/mejl/__init__.py", "")
    skriv(rot, "src/exempel/mejl/skicka.py", MEJL)
    skriv(rot, "src/exempel/gemensamt/__init__.py", "")
    skriv(rot, "src/exempel/gemensamt/tid.py", "from . import annat\n")
    skriv(rot, "src/exempel/ingangar/__init__.py", INGANGAR)
    skriv(rot, "src/exempel/__pycache__/x.py", "")


def test_beroendena_mellan_kontexterna(tmp_path: Path) -> None:
    _paketet(tmp_path)
    resultat = kor_adapter(
        "python_beroenden.py", "--rot", str(tmp_path), "--kontexter", "src/exempel"
    )
    assert resultat.returncode == 0, resultat.stderr
    assert json.loads(resultat.stdout) == {
        "beroenden": {
            "bokning": ["gemensamt"],
            "gemensamt": [],
            "ingangar": ["bokning", "mejl"],
            "mejl": ["bokning", "gemensamt"],
        }
    }


def test_en_katalog_som_inte_finns_ger_ett_tydligt_fel(tmp_path: Path) -> None:
    resultat = kor_adapter("python_beroenden.py", "--rot", str(tmp_path), "--kontexter", "src/x")
    assert resultat.returncode == 1
    assert "src/x" in resultat.stderr


TESTFILEN = """
import pytest

def bevis(page, id_):
    pass

@pytest.mark.scenario("001", "us1_s1")
def test_us1_s1_bokar():
    bevis(None, "us1_s1")

@pytest.mark.scenario("001", "us1_s2")
@pytest.mark.parametrize("x", [1, 2])
def test_us1_s2_avbokar(x):
    id_ = "us1_s2"
    bevis(None, id_)

def test_utan_markning():
    pass
"""

CONFTEST = """
def pytest_configure(config):
    config.addinivalue_line("markers", "scenario(spec, id): acceptansscenariot")
"""


def _testerna(rot: Path) -> dict:
    resultat = kor_adapter("python_tester.py", "--rot", str(rot))
    assert resultat.returncode == 0, resultat.stderr
    data: dict = json.loads(resultat.stdout)
    return data


def test_testerna_med_markningar_och_bevis(tmp_path: Path) -> None:
    skriv(tmp_path, "tests/conftest.py", CONFTEST)
    skriv(tmp_path, "tests/e2e/test_boka.py", TESTFILEN)
    data = _testerna(tmp_path)
    assert data["fel"] == []
    assert data["tester"] == [
        {
            "id": "tests/e2e/test_boka.py::test_us1_s1_bokar",
            "niva": "e2e",
            "namn": "test_us1_s1_bokar",
            "markningar": [["001", "us1_s1"]],
            "bevis": ["us1_s1"],
            "bevis_utan_strang": False,
        },
        {
            "id": "tests/e2e/test_boka.py::test_us1_s2_avbokar",
            "niva": "e2e",
            "namn": "test_us1_s2_avbokar",
            "markningar": [["001", "us1_s2"]],
            "bevis": [],
            "bevis_utan_strang": True,
        },
        {
            "id": "tests/e2e/test_boka.py::test_utan_markning",
            "niva": "e2e",
            "namn": "test_utan_markning",
            "markningar": [],
            "bevis": [],
            "bevis_utan_strang": False,
        },
    ]


def test_en_fil_som_inte_gar_att_samla_in_star_bland_felen(tmp_path: Path) -> None:
    skriv(tmp_path, "tests/unit/test_hel.py", "def test_ok():\n    pass\n")
    skriv(tmp_path, "tests/unit/test_trasig.py", "import finns_inte\n")
    data = _testerna(tmp_path)
    assert data["fel"] == ["tests/unit/test_trasig.py"]
    assert [test["namn"] for test in data["tester"]] == ["test_ok"]


def test_ett_test_direkt_under_tests_har_nivan_tests(tmp_path: Path) -> None:
    skriv(tmp_path, "tests/test_rot.py", "def test_ok():\n    pass\n")
    assert _testerna(tmp_path)["tester"][0]["niva"] == "tests"
