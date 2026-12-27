"""Täckningen per testnivå och totalt, ur LCOV-filer (beslut R8).

Skriptet läser en LCOV-fil per testnivå i datakatalogen (`<niva>.lcov`, som projektets
`make test` skriver). LCOV går att få från de flesta språk: coverage.py (`coverage lcov`), Go
(`gcov2lcov`), Rust (`cargo llvm-cov --lcov`) och JavaScript (`c8`, `nyc`). Avsnittet
`tackning` i `config/grindar.json` säger:

- `data`: datakatalogen, `.tackning` som standard,
- `nivaer`: testnivåerna i rapportens ordning,
- `grindens_nivaer`: nivåerna som grinden jämför tillsammans, till exempel utan e2e,
- `kallor`: katalogerna som räknas, som `src` och `scripts`. Tom lista räknar alla filer.

Täckningen räknar rader (`DA`) och grenar (`BRDA`). En rad eller gren är körd när någon nivå
har kört den. Sökvägarna görs om till projektets rot, också när datan skrevs i en annan
katalog eller ett annat CI-jobb. Med `--skriv-baslinjen` skrivs totalen till
`config/tackning-baslinje.json` (`make tackningsbaslinje`).

    python3 scripts/tackning.py [--rot KATALOG] [--data KATALOG] [--skriv-baslinjen]
"""

# Grindarna kräver lägst Pythonversionen i .python-version (beslut R1).
from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import grindinstallning

BASLINJEN = Path("config") / "tackning-baslinje.json"
INTE_KORD = "inte körd"


@dataclass(frozen=True)
class Andelen:
    """Körda rader och grenar av alla rader och grenar."""

    korda: int = 0
    alla: int = 0

    def __add__(self, annan: Andelen) -> Andelen:
        return Andelen(self.korda + annan.korda, self.alla + annan.alla)

    @property
    def procent(self) -> float:
        """Andelen i procent med en decimal, som grinden och baslinjen jämför."""
        if self.alla == 0:
            return 100.0
        return round(100.0 * self.korda / self.alla, 1)

    def text(self) -> str:
        return f"{self.procent:.1f} %".replace(".", ",")


def summan(andelar: Iterable[Andelen]) -> Andelen:
    return sum(andelar, Andelen())


@dataclass(frozen=True)
class Installningen:
    """Avsnittet `tackning` i `config/grindar.json`."""

    data: str
    nivaer: list[str]
    grindens_nivaer: list[str]
    kallor: list[str]

    @classmethod
    def las(cls, rot: Path) -> Installningen:
        avsnittet = grindinstallning.las_avsnittet(rot, "tackning")
        data = avsnittet.get("data", ".tackning")
        return cls(
            data=data if isinstance(data, str) else ".tackning",
            nivaer=grindinstallning.kravda_texter(avsnittet, "nivaer"),
            grindens_nivaer=grindinstallning.kravda_texter(avsnittet, "grindens_nivaer"),
            kallor=grindinstallning.texterna(avsnittet, "kallor", []),
        )


# --- LCOV ----------------------------------------------------------------------


@dataclass
class Filen:
    """En fils rader och grenar, och om någon nivå har kört dem."""

    rader: dict[str, bool]
    grenar: dict[str, bool]

    def andelen(self) -> Andelen:
        korda = [*self.rader.values(), *self.grenar.values()]
        return Andelen(sum(1 for kord in korda if kord), len(korda))


def _relativ(rot: Path, namn: str, kallor: list[str]) -> str | None:
    """Sökvägen relativt roten, eller None när filen ligger utanför källorna.

    En absolut sökväg som inte ligger under roten, till exempel från ett CI-jobb, görs om
    från den sista källkatalogen i sökvägen."""
    sokvag: Path | None = Path(namn)
    if sokvag is not None and sokvag.is_absolute():
        sokvag = _under_roten(rot, sokvag, kallor)
    if sokvag is None:
        return None
    relativ = sokvag.as_posix()
    if kallor and not any(relativ.startswith(f"{kalla}/") for kalla in kallor):
        return None
    return relativ


def _under_roten(rot: Path, sokvag: Path, kallor: list[str]) -> Path | None:
    try:
        return sokvag.resolve().relative_to(rot.resolve())
    except ValueError:
        pass
    text = sokvag.as_posix()
    start = max((text.rfind(f"/{kalla}/") for kalla in kallor), default=-1)
    return Path(text[start + 1 :]) if start >= 0 else None


def _kord(antal: str) -> bool:
    return antal not in ("-", "") and int(antal) > 0


def _las_posten(rad: str, filen: Filen) -> None:
    """Lägger till en rad (`DA:rad,antal`) eller en gren (`BRDA:rad,block,gren,antal`)."""
    falt, _, varde = rad.partition(":")
    delar = varde.split(",")
    if falt == "DA" and len(delar) >= 2:
        filen.rader[delar[0]] = filen.rader.get(delar[0], False) or _kord(delar[1])
    elif falt == "BRDA" and len(delar) == 4:
        nyckel = ",".join(delar[:3])
        filen.grenar[nyckel] = filen.grenar.get(nyckel, False) or _kord(delar[3])


def las_lcov(rot: Path, fil: Path, kallor: list[str], filerna: dict[str, Filen]) -> None:
    """Läser LCOV-filen och lägger till dess rader och grenar i `filerna`."""
    aktuell: Filen | None = None
    for rad in fil.read_text(encoding="utf-8").splitlines():
        if rad.startswith("SF:"):
            namn = _relativ(rot, rad[3:], kallor)
            aktuell = filerna.setdefault(namn, Filen({}, {})) if namn else None
        elif rad == "end_of_record":
            aktuell = None
        elif aktuell is not None:
            _las_posten(rad, aktuell)


def andelarna(rot: Path, filer: list[Path], kallor: list[str] | None = None) -> dict[str, Andelen]:
    """Andelen per fil relativt roten, med datan i alla filerna ihopslagen."""
    if kallor is None:
        kallor = Installningen.las(rot).kallor
    filerna: dict[str, Filen] = {}
    for fil in filer:
        las_lcov(rot, fil, kallor, filerna)
    return {namn: filen.andelen() for namn, filen in sorted(filerna.items())}


# --- Nivåerna och totalen --------------------------------------------------------


@dataclass(frozen=True)
class Tackningen:
    """Inställningen och datakatalogen, med det som rapporten och grinden räknar."""

    rot: Path
    data: Path
    installningen: Installningen

    def datafilen(self, niva: str) -> Path:
        return self.data / f"{niva}.lcov"

    def datafilerna(self, nivaer: Iterable[str]) -> list[Path]:
        return [self.datafilen(niva) for niva in nivaer if self.datafilen(niva).exists()]

    def andelarna(self, nivaer: Iterable[str]) -> dict[str, Andelen]:
        return andelarna(self.rot, self.datafilerna(nivaer), self.installningen.kallor)

    def saknade_nivaer(self) -> list[str]:
        nivaer = self.installningen.grindens_nivaer
        return [niva for niva in nivaer if not self.datafilen(niva).exists()]

    def grindens_total(self) -> Andelen:
        """Totalen för grindens nivåer. Stannar med ett fel när data saknas för någon, eller när
        filerna inte har några rader i källorna, så att det inte blir 100 %."""
        saknade = self.saknade_nivaer()
        if saknade:
            raise SystemExit(
                f"Täckningsdata saknas i {self.data} för {', '.join(saknade)}. "
                "Kör testerna med täckning först, så jämförs ingen för låg siffra."
            )
        total = summan(self.andelarna(self.installningen.grindens_nivaer).values())
        if total.alla == 0:
            raise SystemExit(
                f"LCOV-filerna i {self.data} har inga rader i källorna "
                f"{', '.join(self.installningen.kallor) or '(alla)'}. "
                "Kontrollera att testverktyget skrev rätt fil och att sökvägarna börjar med "
                "en källkatalog."
            )
        return total


def andelen_i_kallan(andelar: dict[str, Andelen], kalla: str) -> Andelen:
    return summan(andel for fil, andel in andelar.items() if fil.startswith(f"{kalla}/"))


def _kallorna_i_texten(tackningen: Tackningen, andelar: dict[str, Andelen]) -> str:
    kallor = tackningen.installningen.kallor
    if not kallor:
        return summan(andelar.values()).text()
    return "   ".join(f"{kalla}/ {andelen_i_kallan(andelar, kalla).text()}" for kalla in kallor)


def nivans_rad(tackningen: Tackningen, niva: str) -> str:
    """Raden för en testnivå: täckningen per källa, eller att nivån inte är körd."""
    if not tackningen.datafilen(niva).exists():
        return f"  {niva:<12} {INTE_KORD}"
    return f"  {niva:<12} {_kallorna_i_texten(tackningen, tackningen.andelarna([niva]))}"


def totalens_rad(tackningen: Tackningen) -> str:
    """Raden med totalen för grinden, eller att data saknas för den."""
    saknade = tackningen.saknade_nivaer()
    if saknade:
        return f"total          saknas: ingen data för {', '.join(saknade)}"
    andelar = tackningen.andelarna(tackningen.installningen.grindens_nivaer)
    total = summan(andelar.values())
    return f"total          {total.text()}   {_kallorna_i_texten(tackningen, andelar)}"


def _filens_rad(fil: str, andel: Andelen) -> str:
    return f"  {fil:<58} {andel.text():>8}   ({andel.korda} av {andel.alla})"


def rapporten(tackningen: Tackningen) -> list[str]:
    installningen = tackningen.installningen
    alla = tackningen.andelarna(installningen.nivaer)
    return [
        "Täckningen per testnivå, rader och grenar:",
        *(nivans_rad(tackningen, niva) for niva in installningen.nivaer),
        "",
        f"Grinden jämför {', '.join(installningen.grindens_nivaer)} tillsammans:",
        totalens_rad(tackningen),
        "",
        "Filerna, med alla nivåer:",
        *(_filens_rad(fil, andel) for fil, andel in alla.items() if andel.alla),
    ]


# --- Baslinjen och argumenten ------------------------------------------------------


def las_baslinjen(rot: Path) -> dict[str, Any]:
    return grindinstallning.las_json_om_den_finns(rot / BASLINJEN)


def skriv_baslinjen(rot: Path, total: Andelen) -> None:
    """Skriver totalen till baslinjen och behåller det andra som står där."""
    grindinstallning.skriv_json(rot / BASLINJEN, {**las_baslinjen(rot), "total": total.procent})


def tolken(beskrivning: str) -> argparse.ArgumentParser:
    """Tolken för argumenten som täckningen och grinden tar."""
    tolk = grindinstallning.tolken(beskrivning)
    tolk.add_argument("--data", type=Path, default=None, help="katalogen med LCOV-filerna")
    return tolk


def tackningen(args: argparse.Namespace) -> Tackningen:
    installningen = Installningen.las(args.rot)
    data = args.data if args.data is not None else args.rot / installningen.data
    return Tackningen(args.rot, data, installningen)


def main() -> None:
    tolk = tolken("Skriver täckningen per testnivå och totalt (beslut R8).")
    tolk.add_argument(
        "--skriv-baslinjen",
        action="store_true",
        help="skriv totalen till config/tackning-baslinje.json (make tackningsbaslinje)",
    )
    args = tolk.parse_args()
    if args.skriv_baslinjen:
        total = tackningen(args).grindens_total()
        skriv_baslinjen(args.rot, total)
        print(f"Skrev baslinjen {total.text()} till {BASLINJEN}.")
        return
    sys.stdout.write("\n".join(rapporten(tackningen(args))) + "\n")


if __name__ == "__main__":
    main()
