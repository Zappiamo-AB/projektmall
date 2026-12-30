"""Skriptet som märker PR:er med konflikt mot main (beslut R5)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import konflikter as skript

ETIKETT = skript.ETIKETT


KONFLIKTENS_MARKOR = "<!-- projektmall-konflikt -->"


def _pr(nummer: int, mergeable: str, etiketter: tuple[str, ...] = ()) -> skript.Pr:
    return skript.Pr(nummer=nummer, mergeable=mergeable, etiketter=frozenset(etiketter))


def test_konflikt_utan_etikett_far_etikett_och_kommentar() -> None:
    assert skript.atgard(_pr(1, "CONFLICTING")) == skript.Atgard.MARK


def test_konflikt_med_etikett_lamnas_ifred() -> None:
    assert skript.atgard(_pr(1, "CONFLICTING", (ETIKETT,))) == skript.Atgard.INGEN


def test_lost_konflikt_tar_bort_etiketten() -> None:
    assert skript.atgard(_pr(1, "MERGEABLE", (ETIKETT, "annan"))) == skript.Atgard.AVMARK


def test_utan_konflikt_och_etikett_gors_inget() -> None:
    assert skript.atgard(_pr(1, "MERGEABLE")) == skript.Atgard.INGEN


def test_okant_lage_vantar() -> None:
    assert skript.atgard(_pr(1, "UNKNOWN")) == skript.Atgard.INGEN
    assert skript.atgard(_pr(1, "UNKNOWN", (ETIKETT,))) == skript.Atgard.INGEN


def test_las_pr_tolkar_gh_json() -> None:
    data = '[{"number": 28, "mergeable": "CONFLICTING", "labels": [{"name": "konflikt"}]}]'
    assert skript.las_pr(data) == [_pr(28, "CONFLICTING", (ETIKETT,))]


def test_kommentaren_forklarar_varfor_ci_saknas() -> None:
    assert "kör inte" in skript.KOMMENTAR
    assert "git rebase origin/main" in skript.KOMMENTAR


def test_kommentaren_har_receptet_for_en_squash_mergad_bas() -> None:
    assert "git rebase --onto origin/main" in skript.KOMMENTAR


TASKS_FIL = "specs/001-webbplats/tasks.md"
ANNAN_TASKS_FIL = "specs/002-annat/tasks.md"

DIFF_MED_NYA_ID = f"""diff --git a/{TASKS_FIL} b/{TASKS_FIL}
--- a/{TASKS_FIL}
+++ b/{TASKS_FIL}
@@ -360,3 +360,5 @@
 - [X] T192 Oförändrad uppgift
+- [ ] T223 Ny uppgift
+- [ ] T224 Ny uppgift till
 - [ ] T010 Oförändrad uppgift
"""

DIFF_MED_ANDRAD_RAD = f"""diff --git a/{TASKS_FIL} b/{TASKS_FIL}
--- a/{TASKS_FIL}
+++ b/{TASKS_FIL}
@@ -360,3 +360,3 @@
 - [ ] T010 Oförändrad uppgift
-- [ ] T192 Gammal formulering
+- [ ] T192 Ny formulering
"""


def _pr_med_krock(mergeable: str, etiketter: tuple[str, ...] = ()) -> skript.Pr:
    return skript.Pr(
        nummer=1,
        mergeable=mergeable,
        etiketter=frozenset(etiketter),
        id_krockar=("T223", "T224"),
    )


def _tasks(*rader: str) -> str:
    """Texten i en `tasks.md` på `main` med raderna i den ordning de står."""
    return "".join(f"{rad}\n" for rad in rader)


ANNAN_SESSIONS_T223 = "- [ ] T223 En annan sessions uppgift"
ANNAN_SESSIONS_T224 = "- [ ] T224 En annan sessions uppgift till"


def test_krockande_id_ar_pr_ens_tillagda_id_som_finns_pa_main() -> None:
    pa_main = {
        TASKS_FIL: _tasks("- [X] T001 Första", "- [X] T192 Oförändrad uppgift", ANNAN_SESSIONS_T223)
    }
    assert skript.krockande_id(DIFF_MED_NYA_ID, pa_main) == ["T223"]


def test_krockande_id_namns_i_nummerordning() -> None:
    pa_main = {TASKS_FIL: _tasks(ANNAN_SESSIONS_T224, ANNAN_SESSIONS_T223)}
    assert skript.krockande_id(DIFF_MED_NYA_ID, pa_main) == ["T223", "T224"]


def test_nya_id_som_inte_finns_pa_main_krockar_inte() -> None:
    pa_main = {TASKS_FIL: _tasks("- [X] T001 Första", "- [X] T192 Oförändrad uppgift")}
    assert skript.krockande_id(DIFF_MED_NYA_ID, pa_main) == []


def test_andrad_rad_for_en_befintlig_uppgift_ar_ingen_krock() -> None:
    pa_main = {TASKS_FIL: _tasks("- [ ] T010 Oförändrad uppgift", "- [ ] T192 Gammal formulering")}
    assert skript.krockande_id(DIFF_MED_ANDRAD_RAD, pa_main) == []


DIFF_I_ANNAN_SPEC = f"""diff --git a/{ANNAN_TASKS_FIL} b/{ANNAN_TASKS_FIL}
--- a/{ANNAN_TASKS_FIL}
+++ b/{ANNAN_TASKS_FIL}
@@ -10,1 +10,2 @@
 - [ ] T236 Oförändrad uppgift
+- [ ] T223 Ny uppgift i en annan spec
"""

DIFF_SOM_FLYTTAR_TILL_ANNAN_SPEC = f"""diff --git a/{TASKS_FIL} b/{TASKS_FIL}
--- a/{TASKS_FIL}
+++ b/{TASKS_FIL}
@@ -360,2 +360,1 @@
 - [X] T192 Oförändrad uppgift
-- [ ] T223 Gammal formulering
diff --git a/{ANNAN_TASKS_FIL} b/{ANNAN_TASKS_FIL}
--- a/{ANNAN_TASKS_FIL}
+++ b/{ANNAN_TASKS_FIL}
@@ -10,1 +10,2 @@
 - [ ] T236 Oförändrad uppgift
+- [ ] T223 Ny formulering
"""

ANNAN_SPEC_PA_MAIN = _tasks("- [ ] T236 Oförändrad uppgift")


def test_samma_id_i_en_annan_specs_tasks_ar_en_krock() -> None:
    """Uppgifts-id är unika i hela repot (beslut R5)."""
    pa_main = {TASKS_FIL: _tasks(ANNAN_SESSIONS_T223), ANNAN_TASKS_FIL: ANNAN_SPEC_PA_MAIN}
    krockar = skript.krockande_id(DIFF_I_ANNAN_SPEC, pa_main)
    assert krockar == ["T223"]
    pr = skript.Pr(nummer=1, mergeable="MERGEABLE", etiketter=frozenset(), id_krockar=("T223",))
    assert skript.atgard(pr) == skript.Atgard.MARK
    assert "T223" in skript.kommentar(pr)


def test_rad_som_finns_ordagrant_i_en_annan_spec_pa_main_ar_ingen_krock() -> None:
    """Id-krocken gäller oförändrat mellan specar (beslut R5)."""
    pa_main = {
        TASKS_FIL: _tasks("- [X] T223 Ny uppgift i en annan spec"),
        ANNAN_TASKS_FIL: ANNAN_SPEC_PA_MAIN,
    }
    assert skript.krockande_id(DIFF_I_ANNAN_SPEC, pa_main) == []


def test_uppgift_som_flyttas_till_en_annan_spec_ar_ingen_krock() -> None:
    """En uppgift som formuleras om är ingen krock, också mellan specar."""
    pa_main = {
        TASKS_FIL: _tasks("- [X] T192 Oförändrad uppgift", "- [ ] T223 Gammal formulering"),
        ANNAN_TASKS_FIL: ANNAN_SPEC_PA_MAIN,
    }
    assert skript.krockande_id(DIFF_SOM_FLYTTAR_TILL_ANNAN_SPEC, pa_main) == []


def test_tillagd_rad_som_redan_finns_ordagrant_pa_main_ar_ingen_krock() -> None:
    """En staplad PR vars bas har squash-mergats har kvar basens rader i diffen (beslut R5)."""
    pa_main = {TASKS_FIL: _tasks("- [ ] T223 Ny uppgift", "- [ ] T224 Ny uppgift till")}
    assert skript.krockande_id(DIFF_MED_NYA_ID, pa_main) == []


def test_tillagd_rad_som_ar_avbockad_pa_main_med_samma_text_ar_ingen_krock() -> None:
    """*Bocka av* kan ha bockat av basens rader efter merge (beslut R5)."""
    pa_main = {TASKS_FIL: _tasks("- [X] T223 Ny uppgift", "- [x] T224 Ny uppgift till")}
    assert skript.krockande_id(DIFF_MED_NYA_ID, pa_main) == []


def test_tillagd_rad_med_samma_id_men_annan_text_pa_main_ar_en_krock() -> None:
    pa_main = {TASKS_FIL: _tasks("- [ ] T223 Ny uppgift", ANNAN_SESSIONS_T224)}
    assert skript.krockande_id(DIFF_MED_NYA_ID, pa_main) == ["T224"]


def test_pr_utan_angivna_id_krockar_har_inga() -> None:
    assert _pr(1, "MERGEABLE").id_krockar == ()


@pytest.mark.parametrize("mergeable", ["MERGEABLE", "CONFLICTING", "UNKNOWN"])
def test_id_krock_utan_etikett_far_etikett_och_kommentar(mergeable: str) -> None:
    assert skript.atgard(_pr_med_krock(mergeable)) == skript.Atgard.MARK


@pytest.mark.parametrize("mergeable", ["MERGEABLE", "CONFLICTING", "UNKNOWN"])
def test_id_krock_med_etikett_behaller_etiketten(mergeable: str) -> None:
    assert skript.atgard(_pr_med_krock(mergeable, (ETIKETT,))) == skript.Atgard.INGEN


def test_kommentaren_vid_id_krock_namnger_id_na() -> None:
    kommentar = skript.kommentar(_pr_med_krock("MERGEABLE"))
    assert "T223" in kommentar
    assert "T224" in kommentar


def test_kommentaren_vid_bara_textkonflikt_ar_den_vanliga() -> None:
    kommentar = skript.kommentar(_pr(1, "CONFLICTING"))
    assert kommentar.endswith(skript.KOMMENTAR)
    assert skript.KROCKARNAS_SLUT not in kommentar


def test_textkonflikt_och_id_krock_ger_en_enda_kommentar() -> None:
    kommentar = skript.kommentar(_pr_med_krock("CONFLICTING"))
    assert skript.KOMMENTAR in kommentar
    assert "T223, T224" in kommentar


def test_korning_for_en_pr_ror_bara_den_pr_en() -> None:
    pr_lista = [_pr(1, "CONFLICTING"), _pr(2, "MERGEABLE", (ETIKETT,))]
    assert skript.valj_pr(pr_lista, 2) == [pr_lista[1]]


def test_korning_efter_push_till_main_ror_alla_pr() -> None:
    pr_lista = [_pr(1, "CONFLICTING"), _pr(2, "MERGEABLE")]
    assert skript.valj_pr(pr_lista, None) == pr_lista


def test_tomt_nummer_betyder_alla_pr() -> None:
    assert skript.las_nummer([""]) is None
    assert skript.las_nummer([]) is None
    assert skript.las_nummer(["51"]) == 51


# --- Beslutsnummer som redan finns på main (beslut R5) ------------------------------------
# Ett beslut är en fil `specs/<spec>/research/R<nummer>-<namn>.md`. En PR som lägger till ett
# beslut med ett nummer som en annan fil på `main` har, i vilken spec som helst, får etiketten.
# En fil som redan finns på `main` med samma sökväg är ingen krock: en staplad PR vars bas har
# squash-mergats har kvar basens filer i sin diff. Ett beslut som byter namn och behåller sitt
# nummer är inte heller en krock.

RESEARCH_PA_MAIN = [
    "specs/001-arbetssatt/research/R7-publika-repon.md",
    "specs/001-arbetssatt/research/R8-grindar.md",
]


def _diff_med_nytt_beslut(fil: str) -> str:
    return "\n".join(
        [
            f"diff --git a/{fil} b/{fil}",
            "new file mode 100644",
            "--- /dev/null",
            f"+++ b/{fil}",
            "@@ -0,0 +1 @@",
            "+# Beslut",
            "",
        ]
    )


NYTT_BESLUT = [
    ("specs/001-arbetssatt/research/R7-annat-beslut.md", ["R7"]),
    ("specs/002-exempel/research/R8-exempelbeslut.md", ["R8"]),
    ("specs/001-arbetssatt/research/R9-nytt-beslut.md", []),
    ("specs/001-arbetssatt/research/R8-grindar.md", []),
]


@pytest.mark.parametrize(
    ("fil", "krockar"),
    NYTT_BESLUT,
    ids=["samma-spec", "annan-spec", "nytt-nummer", "samma-fil-som-pa-main"],
)
def test_krockande_researchnummer_ar_nya_beslut_vars_nummer_finns_pa_main(
    fil: str, krockar: list[str]
) -> None:
    diff = _diff_med_nytt_beslut(fil)

    assert skript.krockande_researchnummer(diff, RESEARCH_PA_MAIN) == krockar


GAMMALT = "specs/001-arbetssatt/research/R8-grindar.md"
NYTT = "specs/001-arbetssatt/research/R8-grindar-och-matt.md"

OMDOPT_MED_ANDRING = f"""diff --git a/{GAMMALT} b/{NYTT}
similarity index 90%
rename from {GAMMALT}
rename to {NYTT}
index 1111111..2222222 100644
--- a/{GAMMALT}
+++ b/{NYTT}
@@ -1 +1 @@
-# Grindar
+# Grindar och mått
"""

OMDOPT_UTAN_ANDRING = f"""diff --git a/{GAMMALT} b/{NYTT}
similarity index 100%
rename from {GAMMALT}
rename to {NYTT}
"""


@pytest.mark.parametrize(
    "diff", [OMDOPT_MED_ANDRING, OMDOPT_UTAN_ANDRING], ids=["med-andring", "utan-andring"]
)
def test_ett_omdopt_beslut_ar_ingen_krock(diff: str) -> None:
    assert skript.krockande_researchnummer(diff, RESEARCH_PA_MAIN) == []


def test_ett_beslut_som_tar_ett_borttaget_nummer_i_en_annan_fil_ar_ingen_krock() -> None:
    """PR:en tar bort R7 och lägger till ett nytt R7: numret finns bara en gång efter merge."""
    borttaget = "specs/001-arbetssatt/research/R7-publika-repon.md"
    diff = "\n".join(
        [
            f"diff --git a/{borttaget} b/{borttaget}",
            "deleted file mode 100644",
            f"--- a/{borttaget}",
            "+++ /dev/null",
            "@@ -1 +0,0 @@",
            "-# Beslut",
            _diff_med_nytt_beslut("specs/002-exempel/research/R7-flyttat.md"),
        ]
    )

    assert skript.krockande_researchnummer(diff, RESEARCH_PA_MAIN) == []


def _pr_med_researchkrock(etiketter: tuple[str, ...] = ()) -> skript.Pr:
    return skript.Pr(
        nummer=1,
        mergeable="MERGEABLE",
        etiketter=frozenset(etiketter),
        research_krockar=("R7",),
    )


def test_researchkrock_utan_etikett_far_etikett_och_kommentar() -> None:
    assert skript.atgard(_pr_med_researchkrock()) == skript.Atgard.MARK


def test_researchkrock_med_etikett_behaller_etiketten() -> None:
    assert skript.atgard(_pr_med_researchkrock((ETIKETT,))) == skript.Atgard.INGEN


def test_kommentaren_vid_researchkrock_namnger_numret_och_kommandot() -> None:
    text = skript.kommentar(_pr_med_researchkrock())

    assert "R7" in text, text
    assert "scripts/uppgifter.py nasta-research" in text, text


@pytest.mark.parametrize(
    ("mergeable", "id_krockar", "research_krockar"),
    [
        ("CONFLICTING", (), ()),
        ("MERGEABLE", ("T223",), ()),
        ("MERGEABLE", (), ("R7",)),
        ("MERGEABLE", ("T223",), ("R7",)),
        ("CONFLICTING", ("T223",), ()),
        ("CONFLICTING", (), ("R7",)),
        ("CONFLICTING", ("T223",), ("R7",)),
    ],
)
def test_kommentaren_borjar_med_markoren_exakt_en_gang(
    mergeable: str, id_krockar: tuple[str, ...], research_krockar: tuple[str, ...]
) -> None:
    """Markören gör kommentaren från `github-actions[bot]` betrodd (beslut R9 punkt 1)."""
    pr = skript.Pr(1, mergeable, frozenset(), id_krockar, research_krockar)

    kommentar = skript.kommentar(pr)

    assert kommentar.startswith(KONFLIKTENS_MARKOR), kommentar
    assert kommentar.count(KONFLIKTENS_MARKOR) == 1, kommentar


def test_konstanten_har_beslutets_markor() -> None:
    assert skript.MARKOR == KONFLIKTENS_MARKOR


def test_etikettens_beskrivning_ryms_hos_github() -> None:
    assert len(skript.BESKRIVNING) <= 100, skript.BESKRIVNING


SPRAKVAL = "specs/002-exempel/research/R8-språkval.md"
CITERAD_SPRAKVAL = '"b/specs/002-exempel/research/R8-spr\\303\\245kval.md"'


def test_ett_citerat_filnamn_med_a_ring_ar_en_krock() -> None:
    """Git citerar sökvägar med tecken över ASCII, som `+++ "b/…\\303\\245…"`."""
    diff = "\n".join(
        [
            f'diff --git "a/{SPRAKVAL}" {CITERAD_SPRAKVAL}',
            "new file mode 100644",
            "--- /dev/null",
            f"+++ {CITERAD_SPRAKVAL}",
            "@@ -0,0 +1 @@",
            "+# Beslut",
            "",
        ]
    )

    assert skript.krockande_researchnummer(diff, RESEARCH_PA_MAIN) == ["R8"]


def test_ett_andrat_beslut_raknas_inte_som_borttaget() -> None:
    """PR:en ändrar R8 på main och lägger till ett nytt R8: numret finns två gånger efter merge."""
    andrat = "specs/001-arbetssatt/research/R8-grindar.md"
    diff = "\n".join(
        [
            f"diff --git a/{andrat} b/{andrat}",
            "index 1111111..2222222 100644",
            f"--- a/{andrat}",
            f"+++ b/{andrat}",
            "@@ -1 +1 @@",
            "-# Grindar",
            "+# Grindarna",
            _diff_med_nytt_beslut("specs/002-exempel/research/R8-exempelbeslut.md"),
        ]
    )

    assert skript.krockande_researchnummer(diff, RESEARCH_PA_MAIN) == ["R8"]
