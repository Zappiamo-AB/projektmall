"""Ett exempelprojekt för proven av sandlådan, i stället för mallens `agent/projekt.json`.

Projektet liknar en webbplats i Python och TypeScript med egna regler, en ordlista och
infrastruktur, så att proven kan visa att projektets egna filer skyddas. Id:na är påhittade.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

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
