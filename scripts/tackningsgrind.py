"""Täckningsgrinden: den totala täckningen jämförs med baslinjen (beslut R8).

Grinden räknar fram totalen för nivåerna i `grindens_nivaer` (`config/grindar.json`) med
`tackning.py` och jämför den med `config/tackning-baslinje.json` med en decimal. Är totalen
lägre fallerar grinden och skriver båda värdena. Är den högre skriver grinden det, men ändrar
aldrig baslinjen själv. Saknas data för en nivå fallerar grinden med ett tydligt fel i stället
för att jämföra en för låg siffra.

    python3 scripts/tackningsgrind.py [--rot KATALOG] [--data KATALOG]
"""

# Grindarna ska gå att köra med macOS `/usr/bin/python3`, som är Python 3.9.
from __future__ import annotations

import sys

from tackning import BASLINJEN, Andelen, las_baslinjen, tackningen, tolken

UPPDATERA = "Uppdatera baslinjen med `make tackningsbaslinje` och motivera ändringen i PR:en."


def _som_text(procent: float) -> str:
    return f"{procent:.1f} %".replace(".", ",")


def jamfor(total: Andelen, baslinjen: float) -> tuple[bool, str]:
    """Om grinden lyckas, och meningen som säger hur totalen står sig mot baslinjen."""
    varden = f"den totala täckningen är {total.text()} (baslinjen {_som_text(baslinjen)})"
    if total.procent < baslinjen:
        return False, f"Försämring: {varden}. Skriv tester för koden som inte körs."
    if total.procent > baslinjen:
        return True, f"Bättre: {varden}. {UPPDATERA}"
    return True, f"Täckningsgrinden: {varden}, som förut."


def main() -> None:
    args = tolken("Jämför den totala täckningen med baslinjen (beslut R8).").parse_args()
    baslinjen = las_baslinjen(args.rot).get("total")
    if not isinstance(baslinjen, (int, float)):
        raise SystemExit(f"{BASLINJEN} saknar totalen. Skriv den med make tackningsbaslinje.")
    lyckas, meningen = jamfor(tackningen(args).grindens_total(), float(baslinjen))
    print(meningen)
    sys.exit(0 if lyckas else 1)


if __name__ == "__main__":
    main()
