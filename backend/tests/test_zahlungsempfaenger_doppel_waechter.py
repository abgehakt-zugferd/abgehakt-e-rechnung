"""Waechter: Zahlungsempfaenger-Urteil nur an einer Stelle (#340).

Entfernte Doppel-Namen duerfen in app/ nicht mehr vorkommen (Kommentarzeilen
ausgenommen). ohne_ueberweisungsaufforderung wird nur in zahlungsempfaenger.py
gelesen und in auftragszahlung.py definiert.

ansicht.py: lokale Variable ist_gutschrift (nur credit_note/Storno-Verweis)
ist nicht die entfernte pdf_generator-Funktion und bleibt ausgenommen.
"""
from __future__ import annotations

import re

from tests.helpers.quelltext_lint import APP as _APP
from tests.helpers.quelltext_lint import (
    py_zeilen_ohne_kommentar as _py_zeilen_ohne_kommentar,
)

# API der entfernten Doppel; ist_gutschrift nur Def/Import (nicht ansicht-Zuweisung).
_ENTFERNT_API = (
    re.compile(r"\bdef\s+ist_gutschrift\b"),
    re.compile(r"\bimport\b.*\bist_gutschrift\b"),
    re.compile(r",\s*ist_gutschrift\b"),
    re.compile(r"\bzahlung_an_kunde_beleg\b"),
    re.compile(r"\bgutschrift_zahlung_an_kunde\b"),
    re.compile(r"\bcompany_payment_means_xml\b"),
    re.compile(r"\bGUTSCHRIFT_TYPEN\b"),
)

_OHNE_AUFRUF = re.compile(r"\bohne_ueberweisungsaufforderung\s*\(")
_OHNE_ERLAUBT = frozenset({
    "services/zahlungsempfaenger.py",
    "services/auftragszahlung.py",
})


def _treffer_entfernt() -> list[str]:
    funde = []
    for pfad in sorted(_APP.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        for nr, z in enumerate(_py_zeilen_ohne_kommentar(pfad), start=1):
            for muster in _ENTFERNT_API:
                if muster.search(z):
                    funde.append(f"{rel}:{nr}: {z.strip()}")
                    break
    return funde


def test_entfernte_zahlungs_doppel_namen_weg():
    """#340: ist_gutschrift (Def/Import), zahlung_an_kunde_beleg,
    gutschrift_zahlung_an_kunde, company_payment_means_xml, GUTSCHRIFT_TYPEN
    nicht mehr in app/."""
    assert _treffer_entfernt() == []


def test_ohne_ueberweisungsaufforderung_nur_empfaenger():
    """#340: Aufruf nur in zahlungsempfaenger; Definition in auftragszahlung.
    payment_terms_xml und Formular pruefen due_date/payment_terms direkt
    (BT-9/BT-20), nicht ueber diese Funktion."""
    funde = []
    for pfad in sorted(_APP.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        if rel in _OHNE_ERLAUBT:
            continue
        for nr, z in enumerate(_py_zeilen_ohne_kommentar(pfad), start=1):
            if _OHNE_AUFRUF.search(z):
                funde.append(f"{rel}:{nr}: {z.strip()}")
    assert funde == []
