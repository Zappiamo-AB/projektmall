"""Kontrollen att agentens PR:er har ägarens godkännande (beslut R6)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import agarens_godkannande as skript

AGARE = frozenset({"hangvar"})
AGENT = "exempel-agent[bot]"
HUVUD = "abc123"
EGET_BESKED = (
    "Ägaren kan inte godkänna sin egen PR. Stäng den och låt appen öppna en ny från samma gren."
)
VANLIGT_BESKED = "Kräver ägarens godkännande av den senaste commiten"


def _pr(
    forfattare: str = "hangvar",
    pushare: tuple[str, ...] = ("hangvar",),
    granskningar: tuple[skript.Granskning, ...] = (),
    fran_repot: bool = True,
) -> skript.Pr:
    return skript.Pr(
        forfattare=forfattare,
        huvud=HUVUD,
        fran_repot=fran_repot,
        pushare=frozenset(pushare),
        granskningar=granskningar,
    )


def _granskning(granskare: str, lage: str, commit: str = HUVUD) -> skript.Granskning:
    return skript.Granskning(granskare=granskare, lage=lage, commit=commit)


def test_agarens_egen_pr_ar_gron_utan_godkannande() -> None:
    assert skript.bedom(_pr(), AGARE).lage == skript.GRON


def test_agentens_pr_ar_rod_utan_godkannande() -> None:
    beslut = skript.bedom(_pr(forfattare=AGENT, pushare=(AGENT,)), AGARE)
    assert beslut.lage == skript.ROD
    assert "godkänn" in beslut.beskrivning


def test_agentens_pr_ar_gron_nar_agaren_har_godkant_senaste_commiten() -> None:
    pr = _pr(AGENT, (AGENT,), (_granskning("hangvar", "APPROVED"),))
    assert skript.bedom(pr, AGARE).lage == skript.GRON


def test_godkannandet_faller_nar_agenten_pushar_igen() -> None:
    pr = _pr(AGENT, (AGENT,), (_granskning("hangvar", "APPROVED", commit="gammal"),))
    assert skript.bedom(pr, AGARE).lage == skript.ROD


def test_agarens_pr_blir_rod_nar_agenten_har_pushat_till_grenen() -> None:
    assert skript.bedom(_pr(pushare=("hangvar", AGENT)), AGARE).lage == skript.ROD


def test_agarens_pr_som_agenten_pushat_till_blir_gron_efter_godkannande() -> None:
    pr = _pr(pushare=("hangvar", AGENT), granskningar=(_granskning("hangvar", "APPROVED"),))
    assert skript.bedom(pr, AGARE).lage == skript.GRON


def test_godkannande_fran_nagon_annan_an_agaren_raknas_inte() -> None:
    granskningar = (
        _granskning("codescene-access[bot]", "APPROVED"),
        _granskning(AGENT, "APPROVED"),
    )
    assert skript.bedom(_pr(AGENT, (AGENT,), granskningar), AGARE).lage == skript.ROD


def test_agarens_senaste_granskning_galler() -> None:
    granskningar = (
        _granskning("hangvar", "APPROVED"),
        _granskning("hangvar", "CHANGES_REQUESTED"),
    )
    assert skript.bedom(_pr(AGENT, (AGENT,), granskningar), AGARE).lage == skript.ROD


def test_en_kommentar_efter_godkannandet_tar_inte_bort_det() -> None:
    granskningar = (_granskning("hangvar", "APPROVED"), _granskning("hangvar", "COMMENTED"))
    assert skript.bedom(_pr(AGENT, (AGENT,), granskningar), AGARE).lage == skript.GRON


def test_ett_avfart_godkannande_raknas_inte() -> None:
    pr = _pr(AGENT, (AGENT,), (_granskning("hangvar", "DISMISSED"),))
    assert skript.bedom(pr, AGARE).lage == skript.ROD


def test_okand_pushare_ar_rod() -> None:
    """Utan uppgift om vem som har pushat går det inte att veta att PR:en är ägarens."""
    assert skript.bedom(_pr(pushare=()), AGARE).lage == skript.ROD


def test_pr_fran_en_fork_ar_rod() -> None:
    assert skript.bedom(_pr(fran_repot=False), AGARE).lage == skript.ROD


# --- Ägaren är författare och någon annan har pushat (beslut R6 punkt 7, #53) ---------------


@pytest.mark.parametrize(
    "pushare",
    [("hangvar", AGENT), (AGENT,), ("hangvar", "annan"), ("hangvar", AGENT, "annan")],
    ids=["agaren_och_appen", "bara_appen", "agaren_och_en_annan", "alla_tre"],
)
def test_agarens_pr_som_nagon_annan_har_pushat_till_far_ett_eget_besked(
    pushare: tuple[str, ...],
) -> None:
    assert skript.bedom(_pr(pushare=pushare), AGARE) == skript.Beslut(skript.ROD, EGET_BESKED)


@pytest.mark.parametrize(
    "granskningen",
    [
        _granskning(AGENT, "APPROVED"),
        _granskning("annan", "APPROVED"),
        _granskning("hangvar", "APPROVED", commit="gammal"),
        _granskning("hangvar", "DISMISSED"),
        _granskning("hangvar", "CHANGES_REQUESTED"),
        _granskning("hangvar", "COMMENTED"),
    ],
    ids=["appen", "en_annan", "gammal_commit", "avfart", "andringar_begarda", "kommentar"],
)
def test_en_granskning_som_inte_racker_gor_inte_agarens_pr_gron(
    granskningen: skript.Granskning,
) -> None:
    """Det egna beskedet släpper inte igenom något nytt."""
    pr = _pr(pushare=("hangvar", AGENT), granskningar=(granskningen,))
    assert skript.bedom(pr, AGARE) == skript.Beslut(skript.ROD, EGET_BESKED)


@pytest.mark.parametrize(
    "pr",
    [
        _pr(pushare=("hangvar", AGENT), fran_repot=False),
        _pr(fran_repot=False),
        _pr(pushare=()),
        _pr(pushare=(), fran_repot=False),
        _pr(AGENT, (AGENT,)),
        _pr(AGENT, ("hangvar", AGENT)),
        _pr(AGENT, ("hangvar",)),
        _pr(AGENT, (AGENT,), (_granskning("hangvar", "APPROVED", commit="gammal"),)),
        _pr("annan", ("annan", AGENT)),
    ],
    ids=[
        "fork_med_appens_push",
        "fork_med_agarens_push",
        "okand_pushare",
        "fork_med_okand_pushare",
        "appens_pr",
        "appens_pr_med_agarens_push",
        "appens_pr_med_bara_agarens_push",
        "appens_pr_med_gammalt_godkannande",
        "nagon_annans_pr",
    ],
)
def test_ovriga_roda_pr_er_behaller_det_vanliga_beskedet(pr: skript.Pr) -> None:
    assert skript.bedom(pr, AGARE) == skript.Beslut(skript.ROD, VANLIGT_BESKED)


def test_las_pr_tolkar_svaren_fran_github() -> None:
    pr = skript.las_pr(
        pr_json='{"user": {"login": "hangvar"}, "head": {"sha": "abc123", "ref": "gren",'
        ' "repo": {"full_name": "Zappiamo-AB/exempel"}},'
        ' "base": {"repo": {"full_name": "Zappiamo-AB/exempel"}}}',
        aktivitet_json='[[{"actor": {"login": "hangvar"}}], [{"actor": {"login": "x[bot]"}}]]',
        granskningar_json='[[{"user": {"login": "hangvar"}, "state": "APPROVED",'
        ' "commit_id": "abc123"}]]',
    )
    assert pr == _pr(
        pushare=("hangvar", "x[bot]"), granskningar=(_granskning("hangvar", "APPROVED"),)
    )


def test_las_pr_utan_kallrepo_raknas_som_fork() -> None:
    pr = skript.las_pr(
        pr_json='{"user": {"login": "hangvar"}, "head": {"sha": "abc123", "ref": "gren",'
        ' "repo": null}, "base": {"repo": {"full_name": "Zappiamo-AB/exempel"}}}',
        aktivitet_json="[[]]",
        granskningar_json="[[]]",
    )
    assert pr.fran_repot is False


def test_inblandade_ar_forfattare_pushare_och_granskare() -> None:
    pr = _pr(AGENT, ("hangvar", AGENT), (_granskning("annan", "APPROVED"),))
    assert skript.inblandade(pr) == {"hangvar", AGENT, "annan"}


def test_beskrivningen_ryms_i_githubs_status() -> None:
    agarens_med_appens_push = _pr(pushare=("hangvar", AGENT))
    ovriga = (_pr(), _pr(AGENT, (AGENT,)), _pr(fran_repot=False), _pr(pushare=()))
    for pr in (agarens_med_appens_push, *ovriga):
        assert len(skript.bedom(pr, AGARE).beskrivning) <= 140
