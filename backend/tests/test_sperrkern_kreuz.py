"""Kreuztests des Beleg-Sperrkerns (326-3): dieselbe Eingabe an Rechnung und
Aufstellung ergibt dieselbe Ablehnung (Inhaltssperre, Statusuebergang,
Hard-Delete). Ausgelagert aus test_sperrkern.py (Zeilengrenze).
"""
from datetime import date

import pytest

from app.services.aufstellung_guard import (
    AufstellungStateError,
    register_aufstellung_guard,
)
from app.services.invoice_guard import InvoiceStateError, register_invoice_guard
from tests.factories_aufstellung import orm_anlage, orm_aufstellung
from tests.test_invoice_guard import _invoice_with_item

register_invoice_guard()
register_aufstellung_guard()


def _kreuz_beleg(pg_session, art: str, *, status="issued"):
    """Dieselbe Ausgangslage fuer Kreuztests: finalisierter Beleg je Art."""
    if art == "rechnung":
        return _invoice_with_item(pg_session, status=status), InvoiceStateError
    a = orm_aufstellung(
        status=status,
        ausstellungsdatum=date(2026, 10, 1),
        anlagen=[orm_anlage()],
    )
    pg_session.add(a)
    pg_session.commit()
    return a, AufstellungStateError


@pytest.mark.parametrize("art", ["rechnung", "aufstellung"])
def test_kreuz_inhaltssperre_finalisiert_gleiche_ablehnung(pg_session, art):
    """Dieselbe Eingabe (Inhaltsfeld aendern) an beiden Belegarten."""
    obj, err = _kreuz_beleg(pg_session, art)
    if art == "rechnung":
        obj.notes = "nachtraeglich"
    else:
        obj.bemerkung = "nachtraeglich"
    with pytest.raises(err):
        pg_session.commit()
    pg_session.rollback()


@pytest.mark.parametrize("art", ["rechnung", "aufstellung"])
def test_kreuz_status_issued_nach_draft_verboten(pg_session, art):
    """Dieselbe Eingabe (issued -> draft) an beiden Belegarten."""
    obj, err = _kreuz_beleg(pg_session, art, status="issued")
    obj.status = "draft"
    with pytest.raises(err):
        pg_session.commit()
    pg_session.rollback()


@pytest.mark.parametrize("art", ["rechnung", "aufstellung"])
def test_kreuz_hard_delete_verboten(pg_session, art):
    """Dieselbe Eingabe (Hard-Delete am Entwurf) an beiden Belegarten."""
    obj, err = _kreuz_beleg(pg_session, art, status="draft")
    pg_session.delete(obj)
    with pytest.raises(err):
        pg_session.commit()
    pg_session.rollback()
