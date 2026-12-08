"""Haken 'Jahr in Nummer' der Firmenmaske (329-2).

Ein nicht angehakter Haken wird vom Browser gar nicht gesendet. Fehlt das Feld,
heisst das: aus. Naht: POST /settings/firma, gemessen an DB und HTML.
"""
from __future__ import annotations

import re

from tests.test_firmenformular_eingaben_behalten import (
    IBAN_FALSCH,
    _firma,
    _volle_eingabe,
)


def _jahr_haken(html: str) -> str:
    """Das input-Tag des Hakens (per name, die Checkbox hat keine id)."""
    treffer = re.search(r'<input[^>]*name="invoice_year_in_number"[^>]*>', html)
    assert treffer, "Haken 'Jahr in Nummer' fehlt im HTML"
    return treffer.group(0)


def _ohne_haken(**over) -> dict:
    daten = _volle_eingabe(**over)
    del daten["invoice_year_in_number"]
    return daten


def test_jahr_haken_abgewaehlt_wird_gespeichert(client, pg_session):
    assert _firma(pg_session).invoice_year_in_number is True
    r = client.post("/settings/firma", data=_ohne_haken(), follow_redirects=False)
    assert r.status_code == 303
    assert _firma(pg_session).invoice_year_in_number is False


def test_jahr_haken_abgewaehlt_bleibt_bei_fehler_abgewaehlt(client, pg_session):
    r = client.post("/settings/firma", data=_ohne_haken(bank_iban=IBAN_FALSCH))
    assert r.status_code == 200
    assert "checked" not in _jahr_haken(r.text)
    assert _firma(pg_session).invoice_year_in_number is True


def test_jahr_haken_angehakt_wird_gespeichert(client, pg_session):
    """Kontrollfall: 'on' gesendet heisst an."""
    firma = _firma(pg_session)
    firma.invoice_year_in_number = False
    pg_session.commit()
    r = client.post("/settings/firma", data=_volle_eingabe(), follow_redirects=False)
    assert r.status_code == 303
    assert _firma(pg_session).invoice_year_in_number is True
