"""Grindarnas inställning i `config/grindar.json` och anropen till adaptrarna (beslut R8).

Inställningen har ett avsnitt per grind: `arkitektur`, `tackning` och `kravmatris`. Ett skript
kräver bara sitt eget avsnitt. Det som beror på språket står som kommandon till adaptrar, som
skriver JSON på stdout (`docs/grindar.md`). I ett kommando byts `{rot}` mot projektets rot.

    from grindinstallning import las_avsnittet, kor_adaptern
"""

# Grindarna ska gå att köra med macOS `/usr/bin/python3`, som är Python 3.9.
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

REPOTS_ROT = Path(__file__).resolve().parents[1]
INSTALLNINGEN = Path("config") / "grindar.json"


def tolken(beskrivning: str) -> argparse.ArgumentParser:
    """Tolken med `--rot`, som alla grindarnas skript tar."""
    tolk = argparse.ArgumentParser(description=beskrivning)
    tolk.add_argument("--rot", type=Path, default=REPOTS_ROT, help="projektets rot")
    return tolk


def las_json_om_den_finns(fil: Path) -> dict[str, Any]:
    """Filens JSON, eller en tom ordbok när filen saknas eller är tom."""
    if not fil.exists() or not fil.read_text(encoding="utf-8").strip():
        return {}
    data: dict[str, Any] = json.loads(fil.read_text(encoding="utf-8"))
    return data


def skriv_json(fil: Path, data: Any) -> None:
    """JSON med sorterade nycklar och en ny rad sist, så att samma data ger samma text."""
    fil.parent.mkdir(parents=True, exist_ok=True)
    fil.write_text(json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False) + "\n", "utf-8")


def las_avsnittet(rot: Path, namn: str) -> dict[str, Any]:
    """Grindens avsnitt i inställningen. Stannar med ett fel som namnger det som saknas."""
    fil = rot / INSTALLNINGEN
    if not fil.exists():
        raise SystemExit(f"{INSTALLNINGEN} saknas. Se docs/grindar.md.")
    avsnittet = json.loads(fil.read_text(encoding="utf-8")).get(namn)
    if not isinstance(avsnittet, dict):
        raise SystemExit(f"{INSTALLNINGEN} saknar avsnittet {namn}. Se docs/grindar.md.")
    return avsnittet


def texterna(avsnittet: dict[str, Any], nyckel: str, standard: list[str]) -> list[str]:
    """En lista med text i avsnittet, eller standardvärdet när nyckeln saknas."""
    varde = avsnittet.get(nyckel, standard)
    if not isinstance(varde, list) or not all(isinstance(ett, str) for ett in varde):
        raise SystemExit(f"{INSTALLNINGEN}: {nyckel} ska vara en lista med text.")
    return list(varde)


def kravda_texter(avsnittet: dict[str, Any], nyckel: str) -> list[str]:
    """En lista med text som måste finnas i avsnittet och inte får vara tom."""
    if nyckel not in avsnittet or not avsnittet[nyckel]:
        raise SystemExit(f"{INSTALLNINGEN} saknar {nyckel}. Se docs/grindar.md.")
    return texterna(avsnittet, nyckel, [])


def kravd_text(avsnittet: dict[str, Any], nyckel: str) -> str:
    """En text som måste finnas i avsnittet."""
    varde = avsnittet.get(nyckel)
    if not isinstance(varde, str) or not varde:
        raise SystemExit(f"{INSTALLNINGEN} saknar {nyckel}. Se docs/grindar.md.")
    return varde


def kommandot(rot: Path, kommando: list[str]) -> list[str]:
    """Kommandot med `{rot}` utbytt mot projektets rot."""
    return [del_.replace("{rot}", str(rot)) for del_ in kommando]


def kor_adaptern(rot: Path, kommando: list[str]) -> Any:
    """Kör adaptern i projektets rot och läser JSON från stdout. Stannar med ett fel som
    visar kommandot och adapterns utskrift när den misslyckas."""
    kommando = kommandot(rot, kommando)
    try:
        resultat = subprocess.run(kommando, cwd=rot, capture_output=True, text=True, check=False)
    except OSError as fel:
        raise SystemExit(f"Adaptern {' '.join(kommando)} gick inte att starta: {fel}") from fel
    if resultat.returncode != 0:
        raise SystemExit(
            f"Adaptern {' '.join(kommando)} misslyckades:\n{resultat.stdout}{resultat.stderr}"
        )
    try:
        return json.loads(resultat.stdout)
    except ValueError as fel:
        raise SystemExit(f"Adaptern {' '.join(kommando)} skrev inte JSON: {fel}") from fel
