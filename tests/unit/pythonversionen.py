"""Versionen i `.python-version`, den enda källan för golvet och den fasta tolkens version
(beslut R1 punkt 4, issue #21).

Filen läses när ett prov behöver den, inte när modulen importeras, så att prov som inte rör
versionen inte fallerar om filen saknas. Proven skriver inte versionen själva, eftersom ett
prov fallerar om den står någon annanstans än i filen (`test_pythonversion.py`).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

ROT = Path(__file__).resolve().parents[2]
FILNAMN = ".python-version"
# Den fasta tolken är den här sökvägen följd av versionen i filen (beslut R1 punkt 4).
HOMEBREWS_PYTHON = "/opt/homebrew/bin/python"

# Felaktiga innehåll i filen (beslut R1 punkt 4, issue #21). Saknas filen eller har den ett
# annat format än `3.NN` eller `3.NN.N`, med bara ASCII-siffror, startar ingen session och
# hooken nekar. Python och skalskripten godtar exakt samma innehåll (ägarens beslut efter
# förgranskningen av PR #22), så fallen med radslut, NUL och ogiltig UTF-8 skrivs som byte,
# precis som de står i filen.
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
    "tva-radslut",
    "crlf-som-radslut",
    "cr-som-radslut",
    "nul-i-versionen",
    "nul-efter-radslutet",
    "ogiltig-utf8",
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
# Uppmaningen att installera tolken när den saknas (issue #19), med versionen som den står.
BREW_UPPMANINGEN = re.compile(r"brew install python@(3\.\d+(?:\.\d+)?)")
# Efter sökvägen till tolken får inte en rättelsedel följa, men gärna en punkt som avslutar
# meningen.
INGEN_RATTELSEDEL_EFTER = r"(?!\.?\d)"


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


def brew_uppmaningarna(text: str) -> list[str]:
    """Versionerna i varje `brew install python@<version>` i texten (issue #19)."""
    return BREW_UPPMANINGEN.findall(text)


def namner_tolken(text: str, tolken: str) -> bool:
    """Om texten nämner tolkens hela sökväg, utan en rättelsedel efter (issue #19)."""
    return re.search(re.escape(tolken) + INGEN_RATTELSEDEL_EFTER, text) is not None


def med_rattelse(version_: str, rattelse: str = RATTELSEN) -> str:
    """Versionen följd av rättelsedelen, eller bara versionen när rättelsedelen är tom."""
    return f"{version_}.{rattelse}" if rattelse else version_


def _felaktiga_byte(fall: str) -> bytes:
    """Fallen som skrivs exakt som de står, utan att ett radslut läggs till."""
    v = version()
    innehall = {
        "tva-radslut": f"{v}\n\n".encode(),
        "crlf-som-radslut": f"{v}\r\n".encode(),
        "cr-som-radslut": f"{v}\r".encode(),
        "nul-i-versionen": f"{v[:3]}\0{v[3:]}\n".encode(),
        "nul-efter-radslutet": f"{v}\n\0".encode(),
        "ogiltig-utf8": v.encode() + b"\xff\n",
    }
    return innehall[fall]


def felaktigt_innehall(fall: str) -> str | bytes | None:
    """Filens innehåll i ett av fallen i `FELAKTIGA`: text som får ett radslut, byte som
    skrivs som de står, eller None för en saknad fil."""
    try:
        return _felaktiga_byte(fall)
    except KeyError:
        return _felaktig_text(fall)


def _felaktig_text(fall: str) -> str | None:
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


def filens_byte(innehall: str | bytes | None) -> bytes | None:
    """Filens byte: text med ett radslut efter en version, byte som de står, None för ingen fil."""
    if isinstance(innehall, bytes) or innehall is None:
        return innehall
    return f"{innehall}\n".encode() if innehall else b""


def skriv_versionen(rot: Path, innehall: str | bytes | None) -> None:
    """Skriver `.python-version` i `rot` (se `filens_byte`). None tar bort filen."""
    fil = rot / FILNAMN
    byte = filens_byte(innehall)
    if byte is None:
        fil.unlink(missing_ok=True)
        return
    fil.write_bytes(byte)


def naiva_tolken(katalog: Path, innehall: str | None) -> Path:
    """Tolken som ett skript utan formatkontroll hade kört: `<katalog>/python` följt av filens
    innehåll. Katalogerna som sökvägen går igenom skapas, så att den går att följa."""
    text = innehall or ""
    if "/" in text:
        (katalog / f"python{text.split('/')[0]}").mkdir(parents=True, exist_ok=True)
    return Path(os.path.normpath(f"{katalog}/python{text}"))


def _borjar_med_versionen(text: str) -> bool:
    return "/" not in text and text != version() and text.startswith(version())


def naiva_tolkar(katalog: Path, innehall: str | bytes | None) -> list[Path]:
    """Tolkarna som ett skript med en för slapp formatkontroll hade kört: den naiva, och
    `<katalog>/python3.NN` när innehållet börjar med repots version (`3.NN.x` hade annars
    kunnat köra tolken för `3.NN`). För byte, där radslut, NUL eller ogiltig UTF-8 är felet,
    bara den för `3.NN`, eftersom en slapp läsning hade tagit bort felet."""
    if isinstance(innehall, bytes):
        return [katalog / f"python{version()}"]
    text = innehall or ""
    kort = [katalog / f"python{version()}"] if _borjar_med_versionen(text) else []
    return [naiva_tolken(katalog, innehall), *kort]
