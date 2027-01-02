"""Den totala tidsgränsen på testkommandona (beslut R8 punkt 10, issue #63).

    python3 scripts/tidsgrans.py <sekunder> -- <kommando> [argument ...]

Proven kör skriptet som en process. Kommandona som ska avbrytas sover längre än provets egen
gräns. De ärver stdout, så `subprocess` väntar tills varje process som har kvar den är borta: en
barnprocess som överlever fäller provet, utan att provet läser klockan.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

import pytest

TIDSGRANS = Path(__file__).resolve().parents[2] / "scripts" / "tidsgrans.py"
OVERSKRIDEN = 124
GAR_INTE_ATT_STARTA = 127

PROVETS_GRANS = 20  # sekunder, så att ett prov som inte avbryts fallerar i stället för att hänga
SOMNEN = "40"  # längre än provets gräns
GOTT_OM_TID = "60"  # en gräns som inte nås
KORT = "0.3"  # en gräns som alltid nås av ett kommando som sover
# Gränserna som provas i tur och ordning tills barnprocessen har hunnit starta, så att en
# belastad dator inte fäller provet.
VAXANDE_GRANSER = (KORT, "2", "8")

BARNET_STARTAT = "barnet startat"


def _kommandoraden(*argument: str) -> list[str]:
    assert TIDSGRANS.is_file(), "scripts/tidsgrans.py saknas (R8 punkt 10)"
    return [sys.executable, str(TIDSGRANS), *argument]


def _kor(*argument: str, indata: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        _kommandoraden(*argument),
        input=indata,
        capture_output=True,
        text=True,
        check=False,
        timeout=PROVETS_GRANS,
    )


def _kor_i_skalet(
    sekunder: str, skalkod: str, indata: str = ""
) -> subprocess.CompletedProcess[str]:
    return _kor(sekunder, "--", "sh", "-c", skalkod, indata=indata)


# --- Kommandot hinner klart ------------------------------------------------------------------


@pytest.mark.parametrize("slutkod", [0, 3])
def test_ett_kommando_inom_gransen_behaller_sin_slutkod(slutkod: int) -> None:
    svar = _kor_i_skalet(GOTT_OM_TID, f"exit {slutkod}")
    assert svar.returncode == slutkod, svar.stderr


def test_kommandot_arver_stdin_stdout_och_stderr() -> None:
    svar = _kor_i_skalet(GOTT_OM_TID, "cat; echo till stderr >&2", indata="från stdin\n")
    assert (svar.stdout, svar.stderr) == ("från stdin\n", "till stderr\n")


def test_argumenten_nar_kommandot_oforandrade() -> None:
    svar = _kor(GOTT_OM_TID, "--", "printf", "<%s>", "två ord", "--", "$HOME", "")
    assert svar.stdout == "<två ord><--><$HOME><>", svar.stderr


@pytest.mark.parametrize(("signalen", "slutkod"), [("TERM", 143), ("KILL", 137)])
def test_ett_kommando_som_dodas_av_en_signal_ger_128_plus_numret(
    signalen: str, slutkod: int
) -> None:
    svar = _kor_i_skalet(GOTT_OM_TID, f"kill -{signalen} $$")
    assert svar.returncode == slutkod, svar.stderr


# --- Gränsen överskrids ----------------------------------------------------------------------


def test_ett_kommando_over_gransen_ger_124_och_stderr_namner_kommandot_och_gransen() -> None:
    svar = _kor(KORT, "--", "sleep", SOMNEN)
    assert svar.returncode == OVERSKRIDEN, svar.stderr
    assert "sleep" in svar.stderr
    assert KORT in svar.stderr


def _kor_tills_barnet_har_startat(skalkod: str) -> subprocess.CompletedProcess[str]:
    """Svaret med den kortaste av gränserna där barnprocessen hann starta."""
    for sekunder in VAXANDE_GRANSER:
        svar = _kor_i_skalet(sekunder, skalkod)
        if BARNET_STARTAT in svar.stdout:
            return svar
    pytest.fail(f"barnprocessen hann inte starta inom {VAXANDE_GRANSER[-1]} s: {svar.stderr}")


@pytest.mark.parametrize("forst", ["", "trap '' TERM; "], ids=["vanligt", "ignorerar-sigterm"])
def test_barnprocesserna_avbryts_ocksa_nar_gransen_overskrids(forst: str) -> None:
    svar = _kor_tills_barnet_har_startat(f"{forst}sleep {SOMNEN} & echo {BARNET_STARTAT}; wait")
    assert svar.returncode == OVERSKRIDEN, svar.stderr


# --- Skriptet avbryts ------------------------------------------------------------------------


@contextmanager
def _startat(*argument: str) -> Iterator[subprocess.Popen[str]]:
    """Skriptet som en process. Den dödas när provet är klart, också när det har fallerat."""
    process = subprocess.Popen(_kommandoraden(*argument), stdout=subprocess.PIPE, text=True)
    try:
        yield process
    finally:
        process.kill()
        process.communicate()


@contextmanager
def _gruppen_dodas_efterat(gruppen: int) -> Iterator[None]:
    """Kommandots processgrupp lämnas inte kvar när provet har fallerat."""
    try:
        yield
    finally:
        # macOS svarar PermissionError när allt i gruppen redan är klart.
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(gruppen, signal.SIGKILL)


@pytest.mark.parametrize("signalen", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_barnprocesserna_avbryts_ocksa_nar_skriptet_avbryts(signalen: signal.Signals) -> None:
    """Pausen före utskriften ger skriptet tid att börja vänta på kommandot. Skalet leder
    kommandots processgrupp och skriver sitt eget nummer."""
    skalkod = f"sleep {SOMNEN} & sleep 0.3; echo $$; wait"
    with _startat(GOTT_OM_TID, "--", "sh", "-c", skalkod) as process:
        assert process.stdout is not None
        with _gruppen_dodas_efterat(int(process.stdout.readline())):
            process.send_signal(signalen)
            process.communicate(timeout=PROVETS_GRANS)


# --- Kommandot eller argumenten är fel -------------------------------------------------------


def test_ett_kommando_som_inte_finns_ger_127() -> None:
    svar = _kor(GOTT_OM_TID, "--", "kommandot-som-inte-finns")
    assert svar.returncode == GAR_INTE_ATT_STARTA, svar.stderr


def test_en_fil_som_inte_ar_korbar_ger_127(tmp_path: Path) -> None:
    filen = tmp_path / "inte-korbar"
    filen.write_text("#!/bin/sh\n", encoding="utf-8")
    svar = _kor(GOTT_OM_TID, "--", str(filen))
    assert svar.returncode == GAR_INTE_ATT_STARTA, svar.stderr


def _nekas_med_ett_felmeddelande(svar: subprocess.CompletedProcess[str]) -> bool:
    """Ett eget fel utan spårutskrift, och kommandot (`echo`) har inte körts."""
    eget_fel = bool(svar.stderr.strip()) and "Traceback" not in svar.stderr
    return svar.returncode != 0 and eget_fel and svar.stdout == ""


@pytest.mark.parametrize(
    "argument",
    [[], ["5"], ["5", "--"], ["5", "echo", "hej"], ["--", "echo", "hej"]],
    ids=["inga", "bara-gransen", "utan-kommando", "utan-streck", "utan-grans"],
)
def test_fel_argument_ger_ett_felmeddelande(argument: list[str]) -> None:
    svar = _kor(*argument)
    assert _nekas_med_ett_felmeddelande(svar), svar


@pytest.mark.parametrize("gransen", ["", "fem", "0", "-1", "nan", "inf", "-inf", "1e999"])
def test_en_grans_som_inte_ar_ett_andligt_tal_storre_an_0_nekas(gransen: str) -> None:
    svar = _kor(gransen, "--", "echo", "hej")
    assert _nekas_med_ett_felmeddelande(svar), svar
