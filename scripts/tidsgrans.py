#!/usr/bin/env python3
"""Kör ett kommando med en total tidsgräns (beslut R8 punkt 10, issue #63).

    python3 scripts/tidsgrans.py <sekunder> -- <kommando> [argument ...]

macOS saknar GNU `timeout`, så Makefile sätter den totala gränsen på testkommandona med det
här skriptet. Det använder bara standardbiblioteket. Det kommer från Zappiamo-AB/musiksortering.

- Kommandot ärver stdin, stdout och stderr.
- Hinner kommandot klart inom gränsen svarar skriptet med kommandots slutkod. Dödades det av en
  signal är slutkoden 128 plus signalens nummer.
- Överskrider kommandot gränsen avbryts hela processgruppen, också barnprocesserna, och
  skriptet svarar med slutkoden 124, som GNU `timeout`.
- Avbryts skriptet självt med SIGINT (Ctrl-C), SIGTERM eller SIGHUP (en stängd terminal)
  avbryts processgruppen också. SIGKILL kan skriptet inte fånga, så då körs kommandot vidare.
- Ett kommando som inte går att starta ger slutkoden 127.

Processer som körs som en annan användare, till exempel med `sudo`, kan skriptet inte avbryta.
"""

from __future__ import annotations

import math
import os
import signal
import subprocess
import sys
from types import FrameType
from typing import NoReturn

OVERSKRIDEN = 124
GAR_INTE_ATT_STARTA = 127
SIGNALERNA = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
ANVANDNING = "Användning: python3 scripts/tidsgrans.py <sekunder> -- <kommando> [argument ...]"


def tolka_gransen(texten: str) -> float:
    try:
        sekunder = float(texten)
    except ValueError:
        sekunder = math.nan
    if not math.isfinite(sekunder) or sekunder <= 0:
        raise SystemExit(f"Gränsen ska vara ett tal i sekunder, större än 0, inte {texten!r}.")
    return sekunder


def tolka(argument: list[str]) -> tuple[float, list[str]]:
    """Gränsen i sekunder och kommandot, eller SystemExit med ett felmeddelande."""
    if len(argument) < 3 or argument[1] != "--":
        raise SystemExit(ANVANDNING)
    return tolka_gransen(argument[0]), argument[2:]


def avbryt_gruppen(process: subprocess.Popen[bytes]) -> None:
    """Avbryter processen och allt den har startat i samma processgrupp."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        # macOS svarar så också när allt i gruppen redan är klart.
        if process.poll() is None:
            print("tidsgrans: fick inte avbryta kommandot, som körs vidare.", file=sys.stderr)
            return
    process.wait()


def starta(kommando: list[str]) -> subprocess.Popen[bytes]:
    """Startar kommandot i en egen processgrupp, som avbryts när skriptet avbryts.

    Ctrl-C når inte kommandots grupp, så skriptet för det vidare. En signal som kommer medan
    kommandot startar sparas tills processen är känd, så att kommandot inte lämnas kvar.
    """
    under_starten: list[int] = []

    def spara(signalen: int, _ram: FrameType | None) -> None:
        under_starten.append(signalen)

    for signalen in SIGNALERNA:
        signal.signal(signalen, spara)
    process = subprocess.Popen(kommando, start_new_session=True)

    def avbryt(signalen: int, _ram: FrameType | None) -> NoReturn:
        avbryt_gruppen(process)
        raise SystemExit(128 + signalen)

    for signalen in SIGNALERNA:
        signal.signal(signalen, avbryt)
    if under_starten:
        avbryt(under_starten[0], None)
    return process


def slutkoden(svar: int) -> int:
    """Ett kommando som dödades av en signal svarar som i skalet: 128 plus signalens nummer."""
    return 128 - svar if svar < 0 else svar


def kor(sekunder: float, kommando: list[str]) -> int:
    """Kör kommandot och svarar med slutkoden, 124 eller 127."""
    try:
        process = starta(kommando)
    except OSError as fel:
        print(f"tidsgrans: kunde inte starta {kommando[0]}: {fel}", file=sys.stderr)
        return GAR_INTE_ATT_STARTA
    try:
        return slutkoden(process.wait(timeout=sekunder))
    except subprocess.TimeoutExpired:
        avbryt_gruppen(process)
        print(
            f"tidsgrans: {' '.join(kommando)} överskred gränsen på {sekunder:g} s och avbröts.",
            file=sys.stderr,
        )
        return OVERSKRIDEN


if __name__ == "__main__":
    sys.exit(kor(*tolka(sys.argv[1:])))
