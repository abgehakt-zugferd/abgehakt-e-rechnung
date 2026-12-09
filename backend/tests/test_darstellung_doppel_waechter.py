"""Waechter: Anzeige (Geld, Monat, Datum) nur ueber darstellung.py (D-7..D-9).

Ausgelagert aus test_formular_doppel_waechter.py wegen der 300-Zeilen-Grenze;
Begruendung und Muster unveraendert mitgenommen.
"""
from __future__ import annotations

import re

from tests.helpers.quelltext_lint import APP as _APP
from tests.helpers.quelltext_lint import JINJA_KOMMENTAR as _JINJA_KOMMENTAR
from tests.helpers.quelltext_lint import VORLAGEN as _VORLAGEN
from tests.helpers.quelltext_lint import (
    py_zeilen_ohne_kommentar as _py_zeilen_ohne_kommentar,
)


# D-7..D-9: Anzeige (Geld, Monat, Datum) nur ueber darstellung.py.
# Muster bewusst eng: strftime("%Y%m") / "%Y%m%d" (Kundennummer, ZUGFeRD 102)
# und TT.MM.JJJJ in belegsprache/Services bleiben erlaubt; verboten ist nur
# Monatsanzeige "%m... und Geld-replace ausserhalb darstellung/belegsprache.
_ERLAUBT_GELD_MONAT = ("darstellung.py",)
_ERLAUBT_GELD_PREFIX = "services/belegsprache/"
# 339-3: auch die f-String-Formen (.month:02d, :%m/%Y, :%m.%Y) zaehlen als Monat.
_STRFTIME_MONAT = re.compile(
    r"""strftime\(\s*['"]%m|\.month:02d|:%m[/.]%Y"""
)
_GELD_REPLACE = re.compile(r"""\.replace\(\s*["']\.["']\s*,\s*["'],["']\s*\)""")


def test_vorlagen_ohne_strftime():
    """D-7..D-9: Vorlagen formatieren Datum/Zeit nur ueber Darstellungsfilter."""
    treffer = []
    for pfad in sorted(_VORLAGEN.rglob("*.html")):
        ohne = _JINJA_KOMMENTAR.sub("", pfad.read_text(encoding="utf-8"))
        for z in ohne.splitlines():
            if "strftime(" in z:
                treffer.append(
                    f"{pfad.relative_to(_VORLAGEN).as_posix()}: {z.strip()}"
                )
    assert treffer == [], treffer


def test_monat_und_geld_nur_in_darstellung():
    """D-7/D-9: kein Monats-strftime und kein Geld-replace ausser darstellung
    und belegsprache (dort Betrag/Menge der Beleg-PDF-Sprache)."""
    monat, geld = [], []
    for pfad in sorted(_APP.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        if rel in _ERLAUBT_GELD_MONAT or rel.startswith(_ERLAUBT_GELD_PREFIX):
            continue
        for z in _py_zeilen_ohne_kommentar(pfad):
            if _STRFTIME_MONAT.search(z):
                monat.append(f"{rel}: {z.strip()}")
            if _GELD_REPLACE.search(z):
                geld.append(f"{rel}: {z.strip()}")
    assert (monat, geld) == ([], []), {"monat": monat, "geld": geld}


def test_geld_nur_in_belegsprache():
    """339-1: Das deutsche Geldformat (replace-Kette) steht nur in
    belegsprache/grundlagen; darstellung.betrag gibt an betrag_de weiter."""
    geld = []
    for pfad in sorted(_APP.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        if rel.startswith(_ERLAUBT_GELD_PREFIX):
            continue
        for z in _py_zeilen_ohne_kommentar(pfad):
            if _GELD_REPLACE.search(z) or re.search(r"""\{\w+:\.2f\}""", z):
                geld.append(f"{rel}: {z.strip()}")
    assert geld == [], geld


def test_tagesdatum_nur_in_darstellung():
    """D-9 (Nachzug): TT.MM.JJJJ formatiert nur darstellung.datum_de.
    belegsprache/ bleibt ausgenommen: dort formatiert Belegdarstellung das Datum
    je Belegsprache, und darstellung importiert belegsprache (Zyklus)."""
    treffer = []
    for pfad in sorted(_APP.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        if rel == "darstellung.py" or rel.startswith("services/belegsprache/"):
            continue
        for z in _py_zeilen_ohne_kommentar(pfad):
            # 339-3: auch %d.%m.%y und die f-String-Form {d:%d.%m.%Y}.
            if re.search(r"""strftime\(\s*["']%d\.%m\.|:%d\.%m\.""", z):
                treffer.append(f"{rel}: {z.strip()}")
    assert treffer == [], treffer
