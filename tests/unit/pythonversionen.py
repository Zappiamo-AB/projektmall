"""Versionen i `.python-version`, den enda källan för golvet och den fasta tolkens version
(beslut R1 punkt 4, issue #21).

Filen läses när ett prov behöver den, inte när modulen importeras, så att prov som inte rör
versionen inte fallerar om filen saknas. Proven skriver inte versionen själva, eftersom ett
prov fallerar om den står någon annanstans än i filen (`test_pythonversion.py`).
"""

from __future__ import annotations

import os
from pathlib import Path

ROT = Path(__file__).resolve().parents[2]
FILNAMN = ".python-version"
# Den fasta tolken är den här sökvägen följd av versionen i filen (beslut R1 punkt 4).
HOMEBREWS_PYTHON = "/opt/homebrew/bin/python"

# Felaktiga innehåll i filen (beslut R1 punkt 4, issue #21). Saknas filen eller har den ett
# annat format än `3.NN` startar ingen session och hooken nekar.
FELAKTIGA = ("bara-huvudversionen", "sokvag-ut-ur-katalogen", "tom-fil", "saknad-fil")


def version() -> str:
    """Versionen i repots `.python-version`."""
    return (ROT / FILNAMN).read_text(encoding="utf-8").strip()


def fasta_tolken() -> str:
    """Den fasta tolken för versionen i repots fil."""
    return HOMEBREWS_PYTHON + version()


def nasta_version() -> str:
    """En annan version än repots, för proven som byter versionen i filen."""
    huvud, del_ = version().split(".")
    return f"{huvud}.{int(del_) + 1}"


def felaktigt_innehall(fall: str) -> str | None:
    """Filens innehåll i ett av fallen i `FELAKTIGA`, eller None för en saknad fil."""
    innehall = {
        "bara-huvudversionen": "3",
        "sokvag-ut-ur-katalogen": f"{version()}/../x",
        "tom-fil": "",
        "saknad-fil": None,
    }
    return innehall[fall]


def skriv_versionen(rot: Path, innehall: str | None) -> None:
    """Skriver `.python-version` i `rot`, med radslut efter en version. None tar bort filen."""
    fil = rot / FILNAMN
    if innehall is None:
        fil.unlink(missing_ok=True)
        return
    fil.write_text(f"{innehall}\n" if innehall else "", encoding="utf-8")


def naiva_tolken(katalog: Path, innehall: str | None) -> Path:
    """Tolken som ett skript utan formatkontroll hade kört: `<katalog>/python` följt av filens
    innehåll. Katalogerna som sökvägen går igenom skapas, så att den går att följa."""
    text = innehall or ""
    if "/" in text:
        (katalog / f"python{text.split('/')[0]}").mkdir(parents=True, exist_ok=True)
    return Path(os.path.normpath(f"{katalog}/python{text}"))
