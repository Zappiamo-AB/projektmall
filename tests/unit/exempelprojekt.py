"""Ett exempelprojekt för proven av sandlådan, i stället för mallens `agent/projekt.json`.

Projektet liknar en webbplats i Python och TypeScript med egna regler, en ordlista och
infrastruktur, så att proven kan visa att projektets egna filer skyddas. Id:na är påhittade.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import agentprofil
import agentskydd
import agentskyddat
from agentprojekt import Projekt

EXEMPEL = Projekt(
    namn="exempel",
    repo="Zappiamo-AB/exempel",
    app_namn="exempel-agent",
    app_id="1000",
    installation_id="2000",
    anvandar_id="3000",
    skyddade_filer=(
        "config/prisregler.toml",
        "config/arkitektur-baslinje.json",
        "config/tackning-baslinje.json",
        "config/kravmatris-baslinje.json",
        "docs/matt/historik.json",
        "docs/doman/ordlista.md",
        "pyproject.toml",
        "biome.json",
        "frontend/tsconfig.json",
        "package.json",
    ),
    skyddade_kataloger=("infra",),
    vardar=("pypi.org", "files.pythonhosted.org", "registry.npmjs.org"),
    nono_bas="python-dev",
    nono_grupper=("node_runtime",),
)


def byt_skyddet(monkeypatch: pytest.MonkeyPatch, projekt: Projekt) -> None:
    """Hooken och profilen skyddar det här projektet, inte mallens `agent/projekt.json`."""
    skyddat, har_skyddat = agentskyddat.skyddade_monster(projekt)
    monkeypatch.setattr(agentskydd, "SKYDDAT", skyddat)
    monkeypatch.setattr(agentskydd, "HAR_SKYDDAT", har_skyddat)
    poster = agentskyddat.skyddade_poster(projekt)
    monkeypatch.setattr(agentskydd, "SKYDDADE_POSTER", poster)
    over = agentskyddat.overkatalogernas_poster(projekt)
    monkeypatch.setattr(agentskydd, "OVERKATALOGERNAS_POSTER", over)
    monkeypatch.setattr(agentprofil, "PROJEKT", projekt)


def skapa_worktree(katalog: Path, projekt: Projekt) -> Path:
    """En worktree i katalogen, med tomma överkataloger och en tom katalog för en spec."""
    rot = katalog.resolve() / "worktree"
    for over in (*agentskyddat.overkataloger(projekt), "specs/001-webbplats"):
        (rot / over).mkdir(parents=True, exist_ok=True)
    return rot
