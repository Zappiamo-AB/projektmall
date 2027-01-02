"""Måtten i varje PR, räknade ur täckningen, kravmatrisen och arkitekturen (beslut R8).

Skriptet skriver måtten som JSON på stdout, som `scripts/matt.py` gör en kommentar av och
lägger till i historiken. Nycklarna är de i `matt.MATTEN`:

- `tackning`: totalen som täckningsgrinden jämför, och `tackning_alla`: täckningen med alla
  nivåer i `tackning.nivaer`. `None` när datan saknas.
- `scenarier_med_test`, `luckor` och `avvikelser`: kravmatrisen. En lucka är ett
  acceptansscenario utan test som inte kontrolleras för hand. `None` när adaptern inte kunde
  läsa alla testfiler, eftersom talen då vore fel.
- `cykler`, `beroenden`, `par` och `dubbletter`: arkitekturmåtten. Beroendena är kanterna
  mellan kontexterna.

En grind utan avsnitt i `config/grindar.json` ger mått som är `None`.

    python3 scripts/matt_insamling.py [--rot KATALOG] [--data KATALOG] > matt.json

Med `--fran` räknas bara kravmatrisens mått, och de andra tas ur en fil med måtten från en
tidigare körning. CI använder det vid en ändring i bara dokument, som kan ändra `spec.md` men inte
täckningen eller arkitekturen (beslut R8 punkt 8). Ett mått som saknas i filen blir `None`. Går
filen inte att läsa misslyckas skriptet utan att skriva några mått.

    python3 scripts/matt_insamling.py [--rot KATALOG] --fran matt-gron/matt.json > matt.json
"""

# Grindarna kräver lägst Pythonversionen i .python-version (beslut R1).
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import arkitekturmatt
import grindinstallning
import kravmatris
import tackning
from kravmatris_data import las_specarna, samla_testerna
from matt import las_matten

TACKNINGENS_MATT = ("tackning", "tackning_alla")
KRAVMATRISENS_MATT = ("scenarier_med_test", "luckor", "avvikelser")
ARKITEKTURENS_MATT = ("cykler", "beroenden", "par", "dubbletter")


def _saknas(nycklar: tuple[str, ...]) -> dict[str, Any]:
    return dict.fromkeys(nycklar)


def har_avsnittet(rot: Path, namn: str) -> bool:
    installningen = grindinstallning.las_json_om_den_finns(rot / grindinstallning.INSTALLNINGEN)
    return isinstance(installningen.get(namn), dict)


def _procenten(andelar: dict[str, tackning.Andelen]) -> float | None:
    """Täckningen i procent, eller None när filerna inte har några rader."""
    total = tackning.summan(andelar.values())
    return total.procent if total.alla else None


def tackningens_matt(rot: Path, data: Path | None) -> dict[str, Any]:
    """Grindens total och täckningen med alla nivåer, eller None när datan saknas."""
    if not har_avsnittet(rot, "tackning"):
        return _saknas(TACKNINGENS_MATT)
    tackningen = tackning.tackningen(argparse.Namespace(rot=rot, data=data))
    installningen = tackningen.installningen
    grindens = tackningen.andelarna(installningen.grindens_nivaer)
    return {
        "tackning": None if tackningen.saknade_nivaer() else _procenten(grindens),
        "tackning_alla": _procenten(tackningen.andelarna(installningen.nivaer)),
    }


def kravmatrisens_matt(rot: Path) -> dict[str, Any]:
    """Scenarierna med test, luckorna och avvikelserna i kravmatrisen."""
    if not har_avsnittet(rot, "kravmatris"):
        return _saknas(KRAVMATRISENS_MATT)
    specarna = las_specarna(rot)
    insamlade = samla_testerna(rot)
    if insamlade.fel:
        return _saknas(KRAVMATRISENS_MATT)
    scenarierna = [scenario for specen in specarna for scenario in specen.scenarier]
    med_test = [s for s in scenarierna if kravmatris.testerna_for(s, insamlade.testerna)]
    return {
        "scenarier_med_test": len(med_test),
        "luckor": len(kravmatris.luckorna(specarna, insamlade.testerna)),
        "avvikelser": len(kravmatris.avvikelsernas_rader(insamlade.testerna, specarna)),
    }


def arkitekturens_matt(rot: Path) -> dict[str, Any]:
    """Antalet cykler, beroenden, par som ändras ihop och dubblerade block."""
    if not har_avsnittet(rot, "arkitektur"):
        return _saknas(ARKITEKTURENS_MATT)
    rapport = arkitekturmatt.mat(rot).rapport
    kontexterna = rapport["kontexter"].values()
    return {
        "cykler": len(rapport["cykler"]),
        "beroenden": sum(len(kontexten["fan_out"]) for kontexten in kontexterna),
        "par": len(rapport["historik"]["par"]),
        "dubbletter": sum(par["antal_block"] for par in rapport["dubbletter"]["par"]),
    }


def matten(rot: Path, data: Path | None) -> dict[str, Any]:
    return {**tackningens_matt(rot, data), **kravmatrisens_matt(rot), **arkitekturens_matt(rot)}


def matten_fran(rot: Path, fran: Path) -> dict[str, Any]:
    """Täckningens och arkitekturens mått ur filen, och kravmatrisens mått räknade på nytt."""
    tidigare = las_matten(fran)
    hamtade = {namn: tidigare.get(namn) for namn in (*TACKNINGENS_MATT, *ARKITEKTURENS_MATT)}
    return {**hamtade, **kravmatrisens_matt(rot)}


def main() -> None:
    tolk = tackning.tolken("Skriver måtten i varje PR som JSON (beslut R8).")
    tolk.add_argument(
        "--fran",
        type=Path,
        default=None,
        help="filen med måtten från en tidigare körning; bara kravmatrisens mått räknas om",
    )
    args = tolk.parse_args()
    resultatet = matten_fran(args.rot, args.fran) if args.fran else matten(args.rot, args.data)
    sys.stdout.write(json.dumps(resultatet, indent=2) + "\n")


if __name__ == "__main__":
    main()
