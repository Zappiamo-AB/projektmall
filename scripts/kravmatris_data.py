"""Specarna och testerna som kravmatrisen läser (beslut R8).

`las_specarna` läser acceptansscenarierna och FR-kraven i varje `specs/*/spec.md`.
`samla_testerna` kör adaptern i `kravmatris.tester` (`config/grindar.json`), som listar
testerna i projektets språk som JSON på stdout (`docs/grindar.md`):

    {"tester": [{"id": "tests/unit/test_boka.py::test_us1_s1_bokar", "niva": "unit",
                 "namn": "test_us1_s1_bokar", "markningar": [["001", "us1_s1"]],
                 "bevis": ["us1_s1"], "bevis_utan_strang": false}],
     "fel": ["tests/unit/test_trasig.py"]}

`bevis` och `bevis_utan_strang` får saknas. `fel` är filerna som adaptern inte kunde läsa.
"""

# Grindarna ska gå att köra med macOS `/usr/bin/python3`, som är Python 3.9.
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import grindinstallning

SPECKATALOGEN = re.compile(r"^(\d{3})-")
USER_STORY = re.compile(r"^###\s+User Story\s+(\d+)\b")
SCENARIERNAS_RUBRIK = "**Acceptance Scenarios**"
PUNKT = re.compile(r"^(\d+)\.\s+(.*)")
FR_RAD = re.compile(r"^-\s+\*\*(FR-\d+[a-z]?)\*\*")
FR_ID = re.compile(r"\bFR-\d+[a-z]?\b")
MANUELLT = re.compile(r"kontrolleras\s+för\s+hand", flags=re.IGNORECASE)
ID_I_NAMNET = re.compile(r"(?<![a-z0-9])(?:(\d{3})_)?(us\d+_s\d+)(?![0-9])")
SLUT_PA_AVSNITTET = ("#", "---", "**")

Markning = tuple[str, str]


# --- Specarna ----------------------------------------------------------------------


@dataclass(frozen=True)
class Scenario:
    """Ett acceptansscenario: specens nummer, user story, numret och texten."""

    spec: str
    user_story: int
    nummer: int
    text: str

    @property
    def id(self) -> str:
        return f"us{self.user_story}_s{self.nummer}"

    @property
    def manuellt(self) -> bool:
        return MANUELLT.search(self.text) is not None

    @property
    def krav(self) -> set[str]:
        return set(FR_ID.findall(self.text))


@dataclass(frozen=True)
class Specen:
    nummer: str
    scenarier: list[Scenario]
    krav: list[str]


def _avsnittet_efter(rader: list[str], start: int) -> list[str]:
    """Raderna efter `start` fram till nästa rubrik, linje eller fetstilta stycke."""
    slut = start + 1
    while slut < len(rader) and not rader[slut].startswith(SLUT_PA_AVSNITTET):
        slut += 1
    return rader[start + 1 : slut]


def _punkterna(rader: list[str]) -> list[tuple[int, str]]:
    """De numrerade punkterna med sin text. Indragna rader hör till punkten före."""
    punkter: list[tuple[int, list[str]]] = []
    for rad in rader:
        traff = PUNKT.match(rad)
        if traff:
            punkter.append((int(traff.group(1)), [traff.group(2)]))
        elif rad.startswith(" ") and punkter:
            punkter[-1][1].append(rad.strip())
    return [(nummer, " ".join(text)) for nummer, text in punkter]


def _scenarierna_i_user_storyn(spec: str, user_story: int, rader: list[str]) -> list[Scenario]:
    if SCENARIERNAS_RUBRIK not in "\n".join(rader):
        return []
    start = next(i for i, rad in enumerate(rader) if rad.startswith(SCENARIERNAS_RUBRIK))
    return [
        Scenario(spec, user_story, nummer, text)
        for nummer, text in _punkterna(_avsnittet_efter(rader, start))
    ]


def _user_storyns_rader(rader: list[str], start: int) -> list[str]:
    """Raderna i en user story, fram till nästa rubrik på nivå två eller tre."""
    slut = start + 1
    while slut < len(rader) and not rader[slut].startswith(("## ", "### ")):
        slut += 1
    return rader[start:slut]


def _scenarierna(spec: str, rader: list[str]) -> list[Scenario]:
    scenarier = []
    for i, rad in enumerate(rader):
        traff = USER_STORY.match(rad)
        if traff:
            avsnittet = _user_storyns_rader(rader, i)
            scenarier += _scenarierna_i_user_storyn(spec, int(traff.group(1)), avsnittet)
    return scenarier


def las_specen(fil: Path) -> Specen | None:
    traff = SPECKATALOGEN.match(fil.parent.name)
    if traff is None:
        return None
    rader = fil.read_text(encoding="utf-8").splitlines()
    krav = [traff_fr.group(1) for rad in rader if (traff_fr := FR_RAD.match(rad))]
    return Specen(traff.group(1), _scenarierna(traff.group(1), rader), krav)


def las_specarna(rot: Path) -> list[Specen]:
    """Specarna i `specs/*/spec.md`, i nummerordning."""
    specarna = (las_specen(fil) for fil in sorted((rot / "specs").glob("*/spec.md")))
    return [specen for specen in specarna if specen is not None]


# --- Testerna --------------------------------------------------------------------


@dataclass(frozen=True)
class Testet:
    """Ett test: id, nivån, namnet, märkningarna och bevisen."""

    nodeid: str
    niva: str
    namn: str
    markningar: tuple[Markning, ...]
    bevis: tuple[str, ...] = ()
    bevis_utan_strang: bool = False

    @property
    def id_i_namnet(self) -> list[tuple[str | None, str]]:
        """Scenariernas id i namnet, med specens nummer när namnet har det (`test_002_us5_s1`)."""
        return [(traff.group(1), traff.group(2)) for traff in ID_I_NAMNET.finditer(self.namn)]

    def namnet_stammer(self) -> bool:
        """Varje id i namnet har en märkning, med samma spec när namnet har specens nummer."""
        return all(
            any(
                id_ == markt_id and spec in (None, markt_spec)
                for markt_spec, markt_id in self.markningar
            )
            for spec, id_ in self.id_i_namnet
        )


@dataclass(frozen=True)
class Insamlade:
    """Testerna, och filerna som adaptern inte kunde läsa."""

    testerna: list[Testet]
    fel: list[str]


def _fel_i_datan(vad: str) -> SystemExit:
    return SystemExit(f"Adapterns tester stämmer inte med formatet i docs/grindar.md: {vad}")


def _texten(post: dict[str, Any], nyckel: str) -> str:
    varde = post.get(nyckel)
    if not isinstance(varde, str):
        raise _fel_i_datan(f"ett test saknar {nyckel}")
    return varde


def _markningarna(post: dict[str, Any]) -> tuple[Markning, ...]:
    markningar = post.get("markningar", [])
    if not all(isinstance(m, list) and len(m) == 2 for m in markningar):
        raise _fel_i_datan(f"märkningarna i testet {post.get('id')} ska vara [spec, id]")
    return tuple(sorted({(str(spec), str(id_)) for spec, id_ in markningar}))


def testet(post: dict[str, Any]) -> Testet:
    """Ett test ur adapterns data."""
    return Testet(
        nodeid=_texten(post, "id"),
        niva=_texten(post, "niva"),
        namn=_texten(post, "namn"),
        markningar=_markningarna(post),
        bevis=tuple(sorted(str(id_) for id_ in post.get("bevis", []))),
        bevis_utan_strang=bool(post.get("bevis_utan_strang", False)),
    )


def tolka_testerna(data: Any) -> Insamlade:
    """Adapterns data som tester, sorterade efter id. Stannar när formatet inte stämmer."""
    if not isinstance(data, dict) or not isinstance(data.get("tester"), list):
        raise _fel_i_datan("nyckeln tester ska vara en lista")
    testerna = sorted((testet(post) for post in data["tester"]), key=lambda t: t.nodeid)
    return Insamlade(testerna, sorted(str(fil) for fil in data.get("fel", [])))


def samla_testerna(rot: Path) -> Insamlade:
    """Testerna från adaptern i `kravmatris.tester`."""
    avsnittet = grindinstallning.las_avsnittet(rot, "kravmatris")
    kommando = grindinstallning.kravda_texter(avsnittet, "tester")
    return tolka_testerna(grindinstallning.kor_adaptern(rot, kommando))
