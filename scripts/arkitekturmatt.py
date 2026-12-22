"""Arkitekturmåtten: beroenden, cykler, dubbletter och historik (beslut R8).

Avsnittet `arkitektur` i `config/grindar.json` säger var kontexterna ligger (`kontexter`, en
katalog med en underkatalog per kontext), vilken av dem som är kompositionsroten
(`kompositionsrot`, får saknas) och vilken adapter som läser beroendena (`beroenden`). Adaptern
skriver kontexternas beroenden som JSON på stdout (`docs/grindar.md`):

    {"beroenden": {"bokning": ["gemensamt"], "mejl": ["bokning"], "gemensamt": []}}

Skriptet räknar per kontext fan-in (kontexterna som beror på den), fan-out (kontexterna den
beror på) och instabiliteten I = fan-out / (fan-in + fan-out), och vilka cykler som finns
mellan kontexterna. För varje kontext listas kontexterna som använder den direkt och indirekt.
Kompositionsroten är ingen kontext, men rapporten listar vilka kontexter den beror på.
Dubbletterna räknas i `arkitekturdubbletter.py` och historiken i `arkitekturhistorik.py`.

Rapporten är JSON med sorterade nycklar på stdout. Med `--skriv-baslinjen` skrivs den i stället
till baslinjen, utan historikens ändringsfrekvens och ofta ändrade testfiler, som bara står i
rapporten. Trösklarna läses innan baslinjen skrivs, så de behålls.

    python3 scripts/arkitekturmatt.py [--rot KATALOG] [--skriv-baslinjen]
"""

# Grindarna ska gå att köra med macOS `/usr/bin/python3`, som är Python 3.9.
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import arkitekturdubbletter
import grindinstallning
from arkitekturdubbletter import Dubblettblock
from arkitekturhistorik import Kontexterna, Trosklarna, historiken

BASLINJEN = Path("config") / "arkitektur-baslinje.json"
# Delarna av historiken som bara står i rapporten och inte i baslinjen.
BARA_I_RAPPORTEN = ("andringsfrekvens", "ofta_andrade_testfiler")

Beroenden = dict[str, set[str]]


@dataclass(frozen=True)
class Installningen:
    """Avsnittet `arkitektur` i `config/grindar.json`."""

    kontexterna: Kontexterna
    beroenden: list[str]
    dubbletter: arkitekturdubbletter.Installningen

    @classmethod
    def las(cls, rot: Path) -> Installningen:
        avsnittet = grindinstallning.las_avsnittet(rot, "arkitektur")
        rot_ = avsnittet.get("kompositionsrot")
        dubbletter = avsnittet.get("dubbletter", {})
        return cls(
            kontexterna=Kontexterna(
                katalog=grindinstallning.kravd_text(avsnittet, "kontexter"),
                kompositionsrot=rot_ if isinstance(rot_, str) and rot_ else None,
            ),
            beroenden=grindinstallning.kravda_texter(avsnittet, "beroenden"),
            dubbletter=arkitekturdubbletter.Installningen.ur_avsnittet(
                dubbletter if isinstance(dubbletter, dict) else {}
            ),
        )


@dataclass(frozen=True)
class Matningen:
    """Rapporten som JSON-data, och det som grinden namnger utöver rapporten.

    `dubblettblock` är dubbletternas block med rader, och `ignorerade` raderna (`fil:rad`) med
    `jscpd:ignore-start` eller `jscpd:ignore-end`.
    """

    rapport: dict[str, Any]
    dubblettblock: list[Dubblettblock]
    ignorerade: list[str]


# --- Beroendena från adaptern -------------------------------------------------


def _fel_i_datan(vad: str) -> SystemExit:
    return SystemExit(f"Adapterns beroenden stämmer inte med formatet i docs/grindar.md: {vad}")


def _ar_lista_med_text(varde: Any) -> bool:
    return isinstance(varde, list) and all(isinstance(ett, str) for ett in varde)


def _kontrollera_kontexten(kontext: str, andra: Any, kanda: set[str]) -> None:
    """Stannar när kontextens beroenden inte är en lista med kända kontexter."""
    if not _ar_lista_med_text(andra):
        raise _fel_i_datan(f"beroendena för {kontext} ska vara en lista med text")
    okanda = sorted(set(andra) - kanda)
    if okanda:
        raise _fel_i_datan(f"{kontext} beror på okända kontexter: {', '.join(okanda)}")


def tolka_beroendena(data: Any) -> Beroenden:
    """Adapterns data som beroenden. Varje kontext som nämns ska själv vara en nyckel."""
    beroenden = data.get("beroenden") if isinstance(data, dict) else None
    if not isinstance(beroenden, dict):
        raise _fel_i_datan("nyckeln beroenden ska vara en ordbok")
    for kontext, andra in beroenden.items():
        _kontrollera_kontexten(kontext, andra, set(beroenden))
    return {kontext: set(andra) - {kontext} for kontext, andra in beroenden.items()}


# --- Strukturen --------------------------------------------------------------


def _utan_kompositionsroten(beroenden: Beroenden, kompositionsrot: str | None) -> Beroenden:
    return {
        kontext: importerade - {kompositionsrot}
        for kontext, importerade in beroenden.items()
        if kontext != kompositionsrot
    }


def _importerande(beroenden: Beroenden, kontext: str) -> set[str]:
    return {annan for annan, importerade in beroenden.items() if kontext in importerade}


def _instabilitet(fan_in: int, fan_out: int) -> float:
    """I = fan-out / (fan-in + fan-out), och 0.0 för en kontext utan beroenden."""
    if fan_in + fan_out == 0:
        return 0.0
    return round(fan_out / (fan_in + fan_out), 2)


def _kontexternas_matt(beroenden: Beroenden) -> dict[str, Any]:
    matten = {}
    for kontext, importerade in beroenden.items():
        importerande = _importerande(beroenden, kontext)
        matten[kontext] = {
            "fan_in": sorted(importerande),
            "fan_out": sorted(importerade),
            "instabilitet": _instabilitet(len(importerande), len(importerade)),
        }
    return matten


def _nar(beroenden: Beroenden, start: str) -> set[str]:
    """Kontexterna som `start` beror på direkt eller genom andra kontexter."""
    nadda: set[str] = set()
    att_besoka = list(beroenden[start])
    while att_besoka:
        kontext = att_besoka.pop()
        if kontext in nadda:
            continue
        nadda.add(kontext)
        att_besoka.extend(beroenden.get(kontext, set()))
    return nadda


def _cykler(beroenden: Beroenden) -> list[list[str]]:
    """Grupperna av kontexter som når varandra, sorterade. En grupp är en cykel."""
    nar = {kontext: _nar(beroenden, kontext) for kontext in beroenden}
    grupper = set()
    for kontext, nadda in nar.items():
        grupp = {kontext} | {annan for annan in nadda if kontext in nar[annan]}
        if len(grupp) > 1:
            grupper.add(tuple(sorted(grupp)))
    return [list(grupp) for grupp in sorted(grupper)]


def _anvandarna(beroenden: Beroenden) -> dict[str, Any]:
    """Per kontext: kontexterna som använder den direkt och genom andra kontexter."""
    nar = {kontext: _nar(beroenden, kontext) for kontext in beroenden}
    anvandare = {}
    for kontext in beroenden:
        direkt = _importerande(beroenden, kontext)
        alla = {annan for annan, nadda in nar.items() if kontext in nadda}
        anvandare[kontext] = {
            "direkt": sorted(direkt),
            "indirekt": sorted(alla - direkt - {kontext}),
        }
    return anvandare


def strukturen(beroenden: Beroenden, kompositionsrot: str | None) -> dict[str, Any]:
    """Rapportens del om strukturen: kontexterna, cyklerna, användarna och kompositionsroten."""
    kontexterna = _utan_kompositionsroten(beroenden, kompositionsrot)
    roten = beroenden.get(kompositionsrot, set()) if kompositionsrot else set()
    return {
        "cykler": _cykler(kontexterna),
        "ingangar": {"importerar": sorted(roten)},
        "kontexter": _kontexternas_matt(kontexterna),
        "publicerade_moduler": _anvandarna(kontexterna),
    }


# --- Rapporten ---------------------------------------------------------------


def las_baslinjen_om_den_finns(rot: Path) -> dict[str, Any]:
    """Baslinjen, eller en tom baslinje när filen saknas eller är tom."""
    return grindinstallning.las_json_om_den_finns(rot / BASLINJEN)


def mat(rot: Path) -> Matningen:
    """Räknar fram rapporten: strukturen, dubbletterna och historiken."""
    installningen = Installningen.las(rot)
    baslinjen = las_baslinjen_om_den_finns(rot)
    beroenden = tolka_beroendena(grindinstallning.kor_adaptern(rot, installningen.beroenden))
    min_tokens = arkitekturdubbletter.min_tokens_ur_baslinjen(baslinjen)
    trosklarna = Trosklarna.ur_baslinjen(baslinjen.get("historik", {}))
    blocken = arkitekturdubbletter.dubblettblocken(rot, installningen.dubbletter, min_tokens)
    rapport = {
        **strukturen(beroenden, installningen.kontexterna.kompositionsrot),
        "dubbletter": arkitekturdubbletter.dubbletterna(blocken, min_tokens),
        "historik": historiken(rot, installningen.kontexterna, trosklarna),
    }
    ignorerade = arkitekturdubbletter.ignorerade_rader(rot, installningen.dubbletter)
    return Matningen(rapport=rapport, dubblettblock=blocken, ignorerade=ignorerade)


def som_baslinje(rapport: dict[str, Any]) -> dict[str, Any]:
    """Rapporten utan de delar av historiken som bara står i rapporten."""
    historik = {
        nyckel: varde
        for nyckel, varde in rapport["historik"].items()
        if nyckel not in BARA_I_RAPPORTEN
    }
    return {**rapport, "historik": historik}


def main() -> None:
    tolk = grindinstallning.tolken("Skriver arkitekturmåtten som JSON (beslut R8).")
    tolk.add_argument(
        "--skriv-baslinjen",
        action="store_true",
        help="skriv måtten till baslinjen i stället för till stdout (make arkitekturbaslinje)",
    )
    args = tolk.parse_args()
    rapport = mat(args.rot).rapport
    if args.skriv_baslinjen:
        grindinstallning.skriv_json(args.rot / BASLINJEN, som_baslinje(rapport))
    else:
        sys.stdout.write(json.dumps(rapport, sort_keys=True, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
