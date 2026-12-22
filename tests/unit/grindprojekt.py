"""Tillfälliga projekt för proven av grindarna: inställningen, filerna och adaptrarna."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SKRIPTEN = Path(__file__).resolve().parents[2] / "scripts"
ADAPTRARNA = SKRIPTEN / "adaptrar"


def skriv(rot: Path, sokvag: str, text: str) -> Path:
    """Skriver filen under roten och skapar katalogerna som behövs."""
    fil = rot / sokvag
    fil.parent.mkdir(parents=True, exist_ok=True)
    fil.write_text(text, encoding="utf-8")
    return fil


def skriv_json(rot: Path, sokvag: str, data: Any) -> Path:
    return skriv(rot, sokvag, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def las_json(rot: Path, sokvag: str) -> Any:
    return json.loads((rot / sokvag).read_text(encoding="utf-8"))


def installningen(rot: Path, **avsnitt: Any) -> None:
    """Skriver `config/grindar.json` med avsnitten (arkitektur, tackning, kravmatris)."""
    skriv_json(rot, "config/grindar.json", avsnitt)


def adapter_som_skriver(rot: Path, namn: str, data: Any) -> list[str]:
    """Ett adapterkommando som skriver datan som JSON på stdout."""
    fil = skriv_json(rot, f"adaptrar/{namn}.json", data)
    skript = skriv(
        rot,
        f"adaptrar/{namn}.py",
        f"import sys\nsys.stdout.write(open({str(fil)!r}, encoding='utf-8').read())\n",
    )
    return [sys.executable, str(skript)]


def adapter_som_misslyckas(rot: Path, namn: str) -> list[str]:
    skript = skriv(rot, f"adaptrar/{namn}.py", "import sys\nsys.exit('adaptern gick sönder')\n")
    return [sys.executable, str(skript)]


def kor(skript: str, rot: Path, *argument: str) -> subprocess.CompletedProcess[str]:
    """Kör ett av grindarnas skript med `--rot` och fångar utskriften."""
    return subprocess.run(
        [sys.executable, str(SKRIPTEN / skript), "--rot", str(rot), *argument],
        capture_output=True,
        text=True,
        check=False,
    )


def kor_adapter(skript: str, *argument: str) -> subprocess.CompletedProcess[str]:
    """Kör en av Python-adaptrarna och fångar utskriften."""
    return subprocess.run(
        [sys.executable, str(ADAPTRARNA / skript), *argument],
        capture_output=True,
        text=True,
        check=False,
    )
