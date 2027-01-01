"""Varje action i arbetsflödena har en version som kör på Node.js 24 (issue #54).

En action är fäst med commitens SHA och har taggen i en kommentar. Taggens huvudversion är minst
den i `LAGSTA_HUVUDVERSION`, och en action som inte står där är ett fel. Provet läser taggen i
kommentaren. Det kontrollerar inte mot GitHub att SHA:n hör till taggen.

Ett återanvändbart arbetsflöde i samma repo (`./.github/workflows/...`) har ingen SHA och godtas,
eftersom provet läser den filen också. Andra lokala actions är okända och därför fel.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

ARBETSFLODENA = Path(__file__).resolve().parents[2] / ".github" / "workflows"

# Den lägsta huvudversion som vi har kontrollerat kör på Node.js 24, med små bokstäver i namnet.
LAGSTA_HUVUDVERSION = {
    "actions/checkout": 5,
    "actions/upload-artifact": 6,
    "actions/download-artifact": 7,
    "actions/setup-python": 6,
    "astral-sh/setup-uv": 7,
    # En composite action, där setup-bun kör på Node.js 24.
    "anthropics/claude-code-action": 1,
}

SHA = re.compile(r"[0-9a-f]{40}")
TAGGEN = re.compile(r"\s+# v(\d+)(?:\.\d+)*\s*")
LOKALT_FLODE = re.compile(r"\./\.github/workflows/[^/]+\.ya?ml")

INGEN_SHA = "är inte fäst med en SHA på 40 tecken"
INGEN_TAGG = "saknar taggen i en kommentar efter SHA:n, till exempel # v1.2.3"
FOR_GAMMAL = "har en äldre huvudversion än den lägsta som kör på Node.js 24"
OKAND = (
    "är en okänd action: kontrollera runs.using i dess action.yml (för en composite action också "
    "i de actions den använder) och för in den i LAGSTA_HUVUDVERSION"
)


# --- Kontrollen -----------------------------------------------------------------------


@dataclass(frozen=True)
class Anvandning:
    """Värdet i ett `uses`, och det som står efter det på raden."""

    platsen: str
    vardet: str
    resten: str

    @property
    def namnet(self) -> str:
        return self.vardet.partition("@")[0].lower()

    @property
    def har_sha(self) -> bool:
        return SHA.fullmatch(self.vardet.partition("@")[2]) is not None

    @property
    def huvudversionen(self) -> int | None:
        taggen = TAGGEN.fullmatch(self.resten)
        return int(taggen[1]) if taggen else None


def _falten(noden: yaml.Node, namnet: str) -> list[yaml.Node]:
    return [vardet for nyckeln, vardet in noden.value if nyckeln.value == namnet]


def _uses_i_jobbet(jobbet: yaml.Node) -> Iterator[yaml.Node]:
    """`uses` på jobbet, som är ett återanvändbart arbetsflöde, och på jobbets steg."""
    yield from _falten(jobbet, "uses")
    for stegen in _falten(jobbet, "steps"):
        for steget in stegen.value:
            yield from _falten(steget, "uses")


def _uses_i_flodet(texten: str) -> Iterator[yaml.Node]:
    [jobben] = _falten(yaml.compose(texten, Loader=yaml.SafeLoader), "jobs")
    for _, jobbet in jobben.value:
        yield from _uses_i_jobbet(jobbet)


def _anvandningarna(katalog: Path) -> Iterator[Anvandning]:
    """Noderna har sin plats i texten, så kommentaren hittas hur raden än är skriven."""
    for fil in sorted(katalog.glob("*.y*ml")):
        texten = fil.read_text(encoding="utf-8")
        for noden in _uses_i_flodet(texten):
            yield Anvandning(
                platsen=f"{fil.name}, rad {noden.start_mark.line + 1}",
                vardet=str(noden.value),
                resten=texten[noden.end_mark.index :].partition("\n")[0],
            )


def _versionens_fel(anvandningen: Anvandning) -> list[str]:
    lagsta = LAGSTA_HUVUDVERSION.get(anvandningen.namnet)
    if lagsta is None:
        return [OKAND]
    if anvandningen.huvudversionen is None:
        return []
    return [f"{FOR_GAMMAL}, {lagsta}"] if anvandningen.huvudversionen < lagsta else []


def _anvandningens_fel(anvandningen: Anvandning) -> list[str]:
    if LOKALT_FLODE.fullmatch(anvandningen.vardet):
        return []
    fastningen = {
        INGEN_SHA: anvandningen.har_sha,
        INGEN_TAGG: anvandningen.huvudversionen is not None,
    }
    felen = [felet for felet, uppfyllt in fastningen.items() if not uppfyllt]
    return felen + _versionens_fel(anvandningen)


def _felen(katalog: Path) -> list[str]:
    return [
        f"{anvandningen.platsen}: {anvandningen.vardet} {felet}"
        for anvandningen in _anvandningarna(katalog)
        for felet in _anvandningens_fel(anvandningen)
    ]


def test_provet_hittar_actions_i_arbetsflodena() -> None:
    assert list(_anvandningarna(ARBETSFLODENA))


def test_varje_action_i_arbetsflodena_kor_pa_node_24() -> None:
    felen = _felen(ARBETSFLODENA)
    assert not felen, "\n".join(felen)


# --- Kontrollen mot påhittade arbetsflöden --------------------------------------------

EN_SHA = "0123456789abcdef0123456789abcdef01234567"
CHECKOUT = f"actions/checkout@{EN_SHA}"


def _felen_i_steget(katalog: Path, steget: str, fil: str = "prov.yml") -> list[str]:
    """Felen i ett påhittat flöde, där steget börjar på rad 6."""
    flodet = f"name: Prov\njobs:\n  prov:\n    runs-on: ubuntu-latest\n    steps:\n{steget}\n"
    (katalog / fil).write_text(flodet, encoding="utf-8")
    return _felen(katalog)


@pytest.mark.parametrize(
    "steget",
    [
        f"      - uses: {CHECKOUT} # v5",
        f"      - uses: {CHECKOUT} # v5.0.0",
        f"      - uses: {CHECKOUT} # v10.1.0",
        f"      - uses: '{CHECKOUT}' # v5",
        f'      - "uses": "{CHECKOUT}" # v5',
        f"      - name: Koden\n        uses: {CHECKOUT} # v5",
        f"      - uses: Actions/Checkout@{EN_SHA} # v5",
        "      - run: 'echo uses: actions/checkout@v4'",
        f"      # - uses: actions/checkout@v4\n      - uses: {CHECKOUT} # v5",
    ],
    ids=[
        "huvudversionen",
        "hela_versionen",
        "tvasiffrig_huvudversion",
        "enkla_citattecken",
        "dubbla_citattecken",
        "egen_rad",
        "stora_bokstaver",
        "uses_i_skalet",
        "bortkommenterad",
    ],
)
def test_en_fast_action_med_node_24_ar_ratt(tmp_path: Path, steget: str) -> None:
    assert _felen_i_steget(tmp_path, steget) == []


@pytest.mark.parametrize("fil", ["prov.yml", "prov.yaml"])
@pytest.mark.parametrize(
    ("uses", "felet"),
    [
        ("actions/checkout@v5 # v5", INGEN_SHA),
        (f"actions/checkout@{EN_SHA[:7]} # v5", INGEN_SHA),
        ("actions/checkout # v5", INGEN_SHA),
        (CHECKOUT, INGEN_TAGG),
        (f"{CHECKOUT} # main", INGEN_TAGG),
        (f"{CHECKOUT} # v4, ska bli v5", INGEN_TAGG),
        (f"{CHECKOUT} # v4", f"{FOR_GAMMAL}, 5"),
        (f"{CHECKOUT} # v4.3.1", f"{FOR_GAMMAL}, 5"),
        (f"okand/action@{EN_SHA} # v9", OKAND),
        (f"actions/checkout/del@{EN_SHA} # v9", OKAND),
    ],
    ids=[
        "tagg_i_stallet_for_sha",
        "kort_sha",
        "utan_version",
        "utan_kommentar",
        "kommentar_utan_tagg",
        "kommentar_med_mer_an_taggen",
        "for_gammal",
        "for_gammal_hela_versionen",
        "okand_action",
        "okand_del_av_en_kand_action",
    ],
)
def test_en_action_som_inte_haller_kravet_ar_ett_fel(
    tmp_path: Path, uses: str, felet: str, fil: str
) -> None:
    vardet = uses.partition(" #")[0]
    assert _felen_i_steget(tmp_path, f"      - uses: {uses}", fil) == [
        f"{fil}, rad 6: {vardet} {felet}"
    ]


@pytest.mark.parametrize(
    "steget",
    [
        f"      - {{uses: {CHECKOUT}}} # v5",
        f"      - uses: >-\n          {CHECKOUT} # v5",
        f"      - uses: [{CHECKOUT}] # v5",
        "      - uses: # v5",
        "      - uses: ./.github/actions/prov",
        "      - uses: docker://alpine:3.22",
    ],
    ids=["pa_en_rad", "textblock", "lista", "tomt", "lokal_action", "docker"],
)
def test_ett_uses_som_provet_inte_kan_tolka_ar_ett_fel(tmp_path: Path, steget: str) -> None:
    assert _felen_i_steget(tmp_path, steget)


@pytest.mark.parametrize(
    ("uses", "felen"),
    [
        ("./.github/workflows/delat.yml", []),
        (f"okand/repo/.github/workflows/delat.yml@{EN_SHA} # v1", [OKAND]),
    ],
    ids=["i_samma_repo", "i_ett_annat_repo"],
)
def test_ett_ateranvandbart_arbetsflode_provas_ocksa(
    tmp_path: Path, uses: str, felen: list[str]
) -> None:
    flodet = f"name: Prov\njobs:\n  prov:\n    uses: {uses}\n"
    (tmp_path / "prov.yml").write_text(flodet, encoding="utf-8")
    vardet = uses.partition(" #")[0]
    assert _felen(tmp_path) == [f"prov.yml, rad 4: {vardet} {felet}" for felet in felen]
