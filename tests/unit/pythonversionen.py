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
# annat format än `3.NN` eller `3.NN.N`, med bara ASCII-siffror, startar ingen session och
# hooken nekar.
FELAKTIGA = (
    "bara-huvudversionen",
    "sokvag-ut-ur-katalogen",
    "tom-fil",
    "saknad-fil",
    "arabisk-indiska-siffror",
    "arabisk-indisk-siffra-i-rattelsen",
    "punkt-sist",
    "fyra-delar",
    "bokstav-som-rattelse",
)
ARABISK_INDISKA = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
# En rättelsedel, som efter `uv python pin` med en hel version. Den har en eller flera siffror
# (beslut R1 punkt 4).
RATTELSEN = "8"
# Filens giltiga format: utan rättelsedel, och med en av en och en av två siffror.
GILTIGA_RATTELSEDELAR = ("", RATTELSEN, "16")
GILTIGA_FORMAT = ("3.NN", "3.NN.N", "3.NN.NN")
RATTELSEDELAR = GILTIGA_RATTELSEDELAR[1:]
RATTELSEDELARNAS_FORMAT = GILTIGA_FORMAT[1:]


def version() -> str:
    """Versionen `3.NN` i repots `.python-version`, utan en rättelsedel."""
    text = (ROT / FILNAMN).read_text(encoding="utf-8").strip()
    return ".".join(text.split(".")[:2])


def fasta_tolken() -> str:
    """Den fasta tolken för versionen i repots fil."""
    return HOMEBREWS_PYTHON + version()


def nasta_version() -> str:
    """En annan version än repots, för proven som byter versionen i filen."""
    huvud, del_ = version().split(".")
    return f"{huvud}.{int(del_) + 1}"


def med_rattelse(version_: str, rattelse: str = RATTELSEN) -> str:
    """Versionen följd av rättelsedelen, eller bara versionen när rättelsedelen är tom."""
    return f"{version_}.{rattelse}" if rattelse else version_


def felaktigt_innehall(fall: str) -> str | None:
    """Filens innehåll i ett av fallen i `FELAKTIGA`, eller None för en saknad fil."""
    arabisk_rattelse = RATTELSEN.translate(ARABISK_INDISKA)
    innehall = {
        "bara-huvudversionen": "3",
        "sokvag-ut-ur-katalogen": f"{version()}/../x",
        "tom-fil": "",
        "saknad-fil": None,
        "arabisk-indiska-siffror": "3." + version().split(".")[1].translate(ARABISK_INDISKA),
        "arabisk-indisk-siffra-i-rattelsen": f"{version()}.{arabisk_rattelse}",
        "punkt-sist": f"{version()}.",
        "fyra-delar": f"{med_rattelse(version())}.1",
        "bokstav-som-rattelse": f"{version()}.x",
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


def _borjar_med_versionen(text: str) -> bool:
    return "/" not in text and text != version() and text.startswith(version())


def naiva_tolkar(katalog: Path, innehall: str | None) -> list[Path]:
    """Tolkarna som ett skript med en för slapp formatkontroll hade kört: den naiva, och
    `<katalog>/python3.NN` när innehållet börjar med repots version (`3.NN.x` hade annars
    kunnat köra tolken för `3.NN`)."""
    text = innehall or ""
    kort = [katalog / f"python{version()}"] if _borjar_med_versionen(text) else []
    return [naiva_tolken(katalog, innehall), *kort]
