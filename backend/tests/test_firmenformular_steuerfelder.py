"""Steuerfelder der Firmenmaske: jeder Fehler am eigenen Feld (329-3).

Naht: POST /settings/firma, gemessen am HTML (aria-invalid am Feld) und an der DB.
Bisher riet die Maske das Feld aus dem Meldungstext und zeigte nur den ersten
Steuerfehler; "nan" lief an der Pruefung vorbei in eine 500.
"""
from __future__ import annotations

import pytest

from tests.helpers.formular_html import assert_feldfehler, tag_mit_id
from tests.test_firmenformular_eingaben_behalten import (
    _assert_firma_unveraendert,
    _firma,
    _snapshot,
    _volle_eingabe,
)

_STEUERFELDER = ("kst_satz_percent", "soli_auf_kst_percent", "gewerbe_hebesatz")


def _nicht_markiert(html: str, feld: str):
    assert tag_mit_id(html, feld).get("aria-invalid") != "true", feld


@pytest.mark.parametrize("feld, wert, begriff", [
    ("kst_satz_percent", "abc", "Körperschaftsteuer"),
    ("soli_auf_kst_percent", "abc", "Solidaritätszuschlag"),
    ("gewerbe_hebesatz", "abc", "Gewerbehebesatz"),
    ("kst_satz_percent", "nan", "Körperschaftsteuer"),
    ("soli_auf_kst_percent", "NaN", "Solidaritätszuschlag"),
    ("kst_satz_percent", "99", "Körperschaftsteuer"),
])
def test_steuerfehler_am_eigenen_feld(client, pg_session, feld, wert, begriff):
    firma = _firma(pg_session)
    snap = _snapshot(firma)
    r = client.post("/settings/firma", data=_volle_eingabe(**{feld: wert}))
    assert r.status_code == 400
    assert_feldfehler(r.text, feld, begriff)
    for anderes in _STEUERFELDER:
        if anderes != feld:
            _nicht_markiert(r.text, anderes)
    _assert_firma_unveraendert(pg_session, firma, snap)


def test_alle_steuerfehler_auf_einmal(client, pg_session):
    firma = _firma(pg_session)
    snap = _snapshot(firma)
    r = client.post("/settings/firma", data=_volle_eingabe(
        kst_satz_percent="abc", soli_auf_kst_percent="99", gewerbe_hebesatz="50",
    ))
    assert r.status_code == 400
    assert_feldfehler(r.text, "kst_satz_percent", "Körperschaftsteuer")
    assert_feldfehler(r.text, "soli_auf_kst_percent", "Solidaritätszuschlag")
    assert_feldfehler(r.text, "gewerbe_hebesatz", "Gewerbehebesatz")
    _assert_firma_unveraendert(pg_session, firma, snap)
