"""Kontrollen av commitarna på `main` (beslut R5 punkt 6, issue #58).

En commit som inte är mergen av en PR får bara ändra `specs/*/tasks.md` och
`docs/matt/historik.json`. Proven kör skriptet i ett riktigt git-repo (`mainprojekt.py`), och de
flesta försöker få igenom något otillåtet.
"""

import subprocess
from pathlib import Path
from typing import Any

import lasgh
import pytest
from mainprojekt import Commit, Mainprojekt, commit_svar, pr_svar

KODEN = "src/app.py"
TASKS = "specs/001-prov/tasks.md"
HISTORIKEN = "docs/matt/historik.json"

START = Commit({KODEN: "start\n", TASKS: "- [ ] T001\n"})
DIREKTPUSHEN = Commit({KODEN: "otillåten\n"})

GRONT, ROTT, GICK_INTE = 0, 1, 2
Resultat = subprocess.CompletedProcess[str]


@pytest.fixture(scope="module")
def gh_katalogen(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return lasgh.skriv_gh(tmp_path_factory.mktemp("gh"))


@pytest.fixture
def projektet(tmp_path: Path, gh_katalogen: Path) -> Mainprojekt:
    return Mainprojekt(tmp_path, gh_katalogen)


def _utskriften(resultatet: Resultat) -> str:
    return resultatet.stdout + resultatet.stderr


def _kontrollera_utfallet(resultatet: Resultat, koden: int) -> None:
    """Ett fel som skriptet inte fångar ger också 1, så en traceback är aldrig rätt."""
    assert "Traceback" not in resultatet.stderr, resultatet.stderr
    assert resultatet.returncode == koden, _utskriften(resultatet)


def _kontrollera_rott(resultatet: Resultat, *texterna: str) -> None:
    """Utfallet är rött, och texterna (SHA och filer) står i utskriften."""
    _kontrollera_utfallet(resultatet, ROTT)
    saknas = [text for text in texterna if text not in _utskriften(resultatet)]
    assert not saknas, f"saknas i utskriften: {saknas}\n{_utskriften(resultatet)}"


def _avbockningar(antal: int) -> list[Commit]:
    return [Commit({TASKS: f"- [x] T{nummer:03}\n"}) for nummer in range(antal)]


# --- Det som är tillåtet --------------------------------------------------------------


@pytest.mark.parametrize(
    "filerna",
    [
        (TASKS,),
        (HISTORIKEN,),
        (TASKS, "specs/002-annat/tasks.md", HISTORIKEN),
        ("specs/003-årsvis/tasks.md",),
        (),
    ],
    ids=["tasks", "historiken", "flera", "svenska_tecken", "tom_commit"],
)
def test_en_avbockning_ar_tillaten_och_api_fragas_inte(
    projektet: Mainprojekt, filerna: tuple[str, ...]
) -> None:
    start, _ = projektet.bygg(START, Commit(dict.fromkeys(filerna, "ny\n")))
    _kontrollera_utfallet(projektet.kor(start), GRONT)
    assert projektet.anropen() == []


def test_en_squash_merge_av_en_pr_ar_tillaten(projektet: Mainprojekt) -> None:
    start, mergen = projektet.bygg(START, DIREKTPUSHEN)
    projektet.mergad(mergen)
    _kontrollera_utfallet(projektet.kor(start), GRONT)
    anropen = projektet.anropen()
    assert anropen, "API:t frågades inte om commiten"
    fragan = f"repos/{lasgh.REPOT}/commits/{mergen}"
    assert all(fragan in anropet for anropet in anropen), anropen


def test_grenens_egna_commits_i_en_mergecommit_av_en_pr_ger_inte_rott(
    projektet: Mainprojekt,
) -> None:
    """Skriptet följer den första föräldern, så API:t frågas bara om mergecommiten."""
    start, _, grenens_senaste, mergen = projektet.bygg(
        START,
        Commit({KODEN: "ett\n"}),
        Commit({KODEN: "två\n"}),
        Commit({KODEN: "två\n"}, foraldrar=(0, 2)),
    )
    grenen = {"ref": "gren", "sha": grenens_senaste}
    projektet.svara_om(mergen, [pr_svar(mergen, head=grenen)], commit_svar())
    _kontrollera_utfallet(projektet.kor(start), GRONT)
    assert all(mergen in anropet for anropet in projektet.anropen())


def test_mergen_hittas_ocksa_nar_commiten_hor_till_flera_prer(projektet: Mainprojekt) -> None:
    start, mergen = projektet.bygg(START, DIREKTPUSHEN)
    oppen = pr_svar(mergen, number=8, state="open", merged_at=None, merge_commit_sha=None)
    projektet.svara_om(mergen, [oppen, pr_svar(mergen)], commit_svar())
    _kontrollera_utfallet(projektet.kor(start), GRONT)


# --- Otillåtna filer ------------------------------------------------------------------


@pytest.mark.parametrize("till", [(), (TASKS, HISTORIKEN)], ids=["bara_kod", "med_avbockning"])
def test_en_direkt_push_av_kod_ger_rott(projektet: Mainprojekt, till: tuple[str, ...]) -> None:
    pushen = Commit(dict.fromkeys((KODEN, *till), "ny\n"))
    start, sha = projektet.bygg(START, pushen)
    _kontrollera_rott(projektet.kor(start), sha, KODEN)


@pytest.mark.parametrize(
    "filen",
    [
        "specs/a/b/tasks.md",
        "specs/x/spec.md",
        "specs/tasks.md",
        "specs/x/tasks.md.py",
        "specs/x/tasks.md/kod.py",
        "specs/x/Tasks.md",
        "annat/specs/x/tasks.md",
        "docs/matt/annat.json",
        "docs/matt/historik.json.py",
        "annat/docs/matt/historik.json",
    ],
)
def test_en_fil_som_liknar_de_tillatna_ger_rott(projektet: Mainprojekt, filen: str) -> None:
    start, sha = projektet.bygg(START, Commit({filen: "ny\n"}))
    _kontrollera_rott(projektet.kor(start), sha, filen)


@pytest.mark.parametrize("filen", [f"{TASKS}\n", f"{HISTORIKEN}\n"], ids=["tasks", "historiken"])
def test_en_radbrytning_sist_i_ett_tillatet_namn_ger_rott(
    projektet: Mainprojekt, filen: str
) -> None:
    start, sha = projektet.bygg(START, Commit({filen: "ny\n"}))
    _kontrollera_rott(projektet.kor(start), sha)


@pytest.mark.parametrize(
    "andrar",
    [{HISTORIKEN: "start\n"}, {TASKS: "start\n"}, {}],
    ids=["byter_namn_till_historiken", "byter_namn_till_tasks", "tas_bort"],
)
def test_kod_som_byter_namn_eller_tas_bort_ger_rott(
    projektet: Mainprojekt, andrar: dict[str, str]
) -> None:
    """Innehållet är detsamma, så git ser ett namnbyte. Det gamla namnet räknas också."""
    start, sha = projektet.bygg(Commit({KODEN: "start\n"}), Commit(andrar, tar_bort=(KODEN,)))
    _kontrollera_rott(projektet.kor(start), sha, KODEN)


# --- Mergecommits utan PR -------------------------------------------------------------


def test_en_mergecommit_utan_pr_som_tar_in_kod_ger_rott(projektet: Mainprojekt) -> None:
    mergen = Commit(DIREKTPUSHEN.andrar, foraldrar=(0, 1))
    start, _, sha = projektet.bygg(START, DIREKTPUSHEN, mergen)
    _kontrollera_rott(projektet.kor(start), sha, KODEN)


KODEN_I_MERGEN = (
    Commit({TASKS: "ny\n"}, foraldrar=()),
    Commit(START.andrar, foraldrar=(1, 0)),
)
KODEN_I_ROTEN = (
    Commit(DIREKTPUSHEN.andrar, foraldrar=()),
    Commit(foraldrar=(1, 0)),
)


@pytest.mark.parametrize(
    ("historiken", "otillaten"),
    [(KODEN_I_MERGEN, 2), (KODEN_I_ROTEN, 1)],
    ids=["koden_i_mergecommiten", "koden_i_den_fristaende_roten"],
)
def test_en_fristaende_historik_som_forsta_foralder_ger_rott(
    projektet: Mainprojekt, historiken: tuple[Commit, ...], otillaten: int
) -> None:
    shas = projektet.bygg(START, *historiken)
    _kontrollera_rott(projektet.kor(), shas[otillaten], KODEN)


def test_en_fristaende_historik_som_gar_forbi_startpunkten_gar_inte_att_kontrollera(
    projektet: Mainprojekt,
) -> None:
    start, *_ = projektet.bygg(START, *KODEN_I_ROTEN)
    _kontrollera_utfallet(projektet.kor(start), GICK_INTE)


# --- Commits som ser ut som mergen av en PR -------------------------------------------


@pytest.mark.parametrize(
    "avvikelsen",
    [
        {"merged_at": None},
        {"base": {"ref": "utveckling"}},
        {"merge_commit_sha": "a" * 40},
        {"merge_commit_sha": None},
    ],
    ids=["inte_mergad", "mot_en_annan_gren", "en_annan_mergecommit", "utan_mergecommit"],
)
def test_en_pr_som_inte_mergades_till_main_med_commiten_ger_rott(
    projektet: Mainprojekt, avvikelsen: dict[str, Any]
) -> None:
    start, sha = projektet.bygg(START, DIREKTPUSHEN)
    projektet.svara_om(sha, [pr_svar(sha, **avvikelsen)], commit_svar())
    _kontrollera_rott(projektet.kor(start), sha, KODEN)


def test_prens_egen_signerade_commit_som_pushas_direkt_ger_rott(projektet: Mainprojekt) -> None:
    start, sha = projektet.bygg(START, DIREKTPUSHEN)
    projektet.svara_om(sha, [pr_svar(sha, head={"ref": "gren", "sha": sha})], commit_svar())
    _kontrollera_rott(projektet.kor(start), sha, KODEN)


def test_kraven_maste_uppfyllas_av_en_och_samma_pr(projektet: Mainprojekt) -> None:
    start, sha = projektet.bygg(START, DIREKTPUSHEN)
    prerna = [pr_svar(sha, merged_at=None), pr_svar(sha, number=8, merge_commit_sha="a" * 40)]
    projektet.svara_om(sha, prerna, commit_svar())
    _kontrollera_rott(projektet.kor(start), sha, KODEN)


@pytest.mark.parametrize(
    "commiten",
    [
        commit_svar(verifierad=False),
        commit_svar(committer="agaren"),
        commit_svar(committer="agaren", namnet="web-flow"),
        commit_svar(committer=None, namnet="web-flow"),
    ],
    ids=["osignerad", "fel_committer", "bara_namnet_i_git", "utan_konto"],
)
def test_en_commit_som_github_inte_har_skapat_ger_rott(
    projektet: Mainprojekt, commiten: dict[str, Any]
) -> None:
    start, sha = projektet.bygg(START, DIREKTPUSHEN)
    projektet.svara_om(sha, [pr_svar(sha)], commiten)
    _kontrollera_rott(projektet.kor(start), sha, KODEN)


def test_en_signerad_commit_utan_pr_ger_rott(projektet: Mainprojekt) -> None:
    start, sha = projektet.bygg(START, DIREKTPUSHEN)
    projektet.svara_om(sha, [], commit_svar())
    _kontrollera_rott(projektet.kor(start), sha, KODEN)


# --- Urvalet --------------------------------------------------------------------------


def test_en_bakdaterad_commit_ger_rott(projektet: Mainprojekt) -> None:
    ar_2001 = 978_307_200
    bakdaterad = Commit(DIREKTPUSHEN.andrar, datum=ar_2001)
    start, sha, *_ = projektet.bygg(START, bakdaterad, *_avbockningar(2))
    _kontrollera_rott(projektet.kor(start), sha, KODEN)


def test_fler_an_hundra_avbockningar_doljer_inte_en_otillaten_commit(
    projektet: Mainprojekt,
) -> None:
    start, sha, *_ = projektet.bygg(START, DIREKTPUSHEN, *_avbockningar(101))
    _kontrollera_rott(projektet.kor(start), sha, KODEN)
    assert all(sha in anropet for anropet in projektet.anropen())


def test_de_femtio_senaste_som_andrar_annat_an_de_tillatna_filerna_kontrolleras(
    projektet: Mainprojekt,
) -> None:
    """49 merger av PR:er och några avbockningar ligger ovanför den femtionde, som är otillåten.
    Den femtioförsta är också otillåten, men kontrolleras inte."""
    mergerna = [Commit({KODEN: f"merge {nummer}\n"}) for nummer in range(49)]
    de_otillatna = (Commit({"src/b.py": "b\n"}), Commit({"src/a.py": "a\n"}))
    start, femtioforsta, femtionde, *resten = projektet.bygg(
        START, *de_otillatna, *mergerna, *_avbockningar(3)
    )
    for mergen in resten[:49]:
        projektet.mergad(mergen)
    resultatet = projektet.kor(start)
    _kontrollera_rott(resultatet, femtionde, "src/a.py")
    assert femtioforsta not in _utskriften(resultatet)


def test_varje_otillaten_commit_skrivs_ut(projektet: Mainprojekt) -> None:
    start, forsta, mergen, andra = projektet.bygg(
        START, Commit({"src/a.py": "a\n"}), DIREKTPUSHEN, Commit({"src/b.py": "b\n"})
    )
    projektet.mergad(mergen)
    _kontrollera_rott(projektet.kor(start), forsta, andra, "src/a.py", "src/b.py")


# --- Startpunkten ---------------------------------------------------------------------


def test_utan_startpunkt_borjar_kontrollen_vid_rotcommiten(projektet: Mainprojekt) -> None:
    roten, *_ = projektet.bygg(START, *_avbockningar(1))
    _kontrollera_rott(projektet.kor(), roten, KODEN)


def test_startpunkten_och_allt_fore_den_kontrolleras_inte(projektet: Mainprojekt) -> None:
    *_, start, _ = projektet.bygg(START, DIREKTPUSHEN, Commit({KODEN: "b\n"}), *_avbockningar(1))
    _kontrollera_utfallet(projektet.kor(start), GRONT)
    assert projektet.anropen() == []


def test_startpunkten_far_vara_den_senaste_commiten(projektet: Mainprojekt) -> None:
    *_, senaste = projektet.bygg(START, DIREKTPUSHEN)
    _kontrollera_utfallet(projektet.kor(senaste), GRONT)


@pytest.mark.parametrize(
    "startpunkten",
    ["main", "HEAD", "--all", "g" * 40, "a" * 40, "a" * 41],
    ids=["gren", "head", "flagga", "inte_hex", "finns_inte", "for_lang"],
)
def test_en_ogiltig_startpunkt_gar_inte_att_kontrollera_fran(
    projektet: Mainprojekt, startpunkten: str
) -> None:
    projektet.bygg(Commit({TASKS: "ny\n"}))
    _kontrollera_utfallet(projektet.kor(startpunkten), GICK_INTE)


def test_en_forkortad_sha_ar_ingen_giltig_startpunkt(projektet: Mainprojekt) -> None:
    start, _ = projektet.bygg(START, *_avbockningar(1))
    _kontrollera_utfallet(projektet.kor(start[:12]), GICK_INTE)


def test_en_startpunkt_i_en_mergad_gren_finns_inte_pa_main(projektet: Mainprojekt) -> None:
    mergen = Commit(DIREKTPUSHEN.andrar, foraldrar=(0, 1))
    _, i_grenen, sha = projektet.bygg(START, DIREKTPUSHEN, mergen)
    projektet.mergad(sha)
    _kontrollera_utfallet(projektet.kor(i_grenen), GICK_INTE)


# --- Fel från git och API:t -----------------------------------------------------------


@pytest.mark.parametrize("status", [403, 404, 500])
@pytest.mark.parametrize("andpunkten", ["commits/{}/pulls", "commits/{}"], ids=["prer", "commit"])
def test_ett_fel_fran_api_ger_inte_gront(
    projektet: Mainprojekt, andpunkten: str, status: int
) -> None:
    start, sha = projektet.bygg(START, DIREKTPUSHEN)
    projektet.mergad(sha)
    projektet.svara_med_fel(andpunkten.format(sha), status)
    _kontrollera_utfallet(projektet.kor(start), GICK_INTE)


def test_en_otillaten_commit_skrivs_ut_ocksa_nar_api_sedan_ger_fel(projektet: Mainprojekt) -> None:
    """Skriptet går bakåt från `main`, så den senaste commiten hittas före felet."""
    start, med_fel, otillaten = projektet.bygg(START, DIREKTPUSHEN, Commit({"src/a.py": "a\n"}))
    projektet.svara_med_fel(f"commits/{med_fel}/pulls", 500)
    resultatet = projektet.kor(start)
    _kontrollera_utfallet(resultatet, GICK_INTE)
    assert otillaten in _utskriften(resultatet)
    assert "src/a.py" in _utskriften(resultatet)


def test_ett_fel_fran_git_ger_inte_gront(projektet: Mainprojekt) -> None:
    """Katalogen är inget git-repo."""
    _kontrollera_utfallet(projektet.kor(), GICK_INTE)


# --- Filnamn i utskriften -------------------------------------------------------------


@pytest.mark.parametrize(
    "filen",
    [
        "fore\n::warning::efter",
        "fore\r::warning::efter",
        "fore\n  ::warning::efter",
        "::warning::fore efter",
        "fore ##[warning]efter",
        "fore\udcff efter",
    ],
    ids=["radbrytning", "vagnretur", "indraget", "forst", "aldre_form", "inte_utf8"],
)
def test_ett_filnamn_kan_inte_ge_en_egen_rad_eller_ett_kommando(
    projektet: Mainprojekt, filen: str
) -> None:
    start, sha = projektet.bygg(START, Commit({filen: "ny\n"}))
    resultatet = projektet.kor(start)
    _kontrollera_rott(resultatet, sha)
    raderna = _utskriften(resultatet).splitlines()
    assert [rad for rad in raderna if "fore" in rad and "efter" in rad], raderna
    assert not [rad for rad in raderna if rad.lstrip().startswith("::warning::")], raderna
    assert not [rad for rad in raderna if "##[warning]" in rad], raderna
