"""Sperrkern (D-3): eine GoBD-Sperre fuer Rechnung und Aufstellung.

Schliesst die Luecke beim Anhaengen von Positionen/Anlagen an finalisierte
Belege ueber die ORM-Beziehung (Parent geladen, FK vor Flush noch None).
"""
from datetime import date, datetime, timedelta, timezone

import pytest

from app.services.aufstellung_guard import (
    AufstellungStateError,
    register_aufstellung_guard,
)
from app.services.invoice_guard import InvoiceStateError, register_invoice_guard
from tests.factories_aufstellung import orm_anlage, orm_aufstellung
from tests.test_invoice_guard import _invoice_with_item, _item

register_invoice_guard()
register_aufstellung_guard()


def _position_anhaengen(inv, weg: str):
    """Eine neue Position an die Rechnung haengen — genau ein Weg je Aufruf."""
    neu = _item(position=2, description="Angehaengt")
    if weg == "append":
        inv.items.append(neu)
    elif weg == "kindseite":
        neu.invoice = inv
        # Kindseite allein reicht; add stellt sicher, dass die Session die Zeile kennt.
        return neu
    elif weg == "extend":
        inv.items.extend([neu])
    else:
        raise AssertionError(f"unbekannter Anhaenge-Weg: {weg}")
    return neu


@pytest.mark.parametrize("status", ["issued", "paid", "cancelled"])
@pytest.mark.parametrize("weg", ["append", "kindseite", "extend"])
def test_position_an_finalisierte_rechnung_anhaengen_abgewiesen(pg_session, status, weg):
    inv = _invoice_with_item(pg_session, status=status)
    neu = _position_anhaengen(inv, weg)
    if weg == "kindseite":
        pg_session.add(neu)
    with pytest.raises(InvoiceStateError):
        pg_session.commit()
    pg_session.rollback()


def test_position_an_entwurf_anhaengen_erlaubt(pg_session):
    """Kontrollfall: an draft darf angehaengt werden (Storno baut items an NEUER Rechnung)."""
    inv = _invoice_with_item(pg_session, status="draft")
    _position_anhaengen(inv, "append")
    pg_session.commit()
    assert len(inv.items) == 2


@pytest.mark.parametrize("status", ["issued", "cancelled"])
def test_anlage_an_finalisierte_aufstellung_anhaengen_abgewiesen(pg_session, status):
    """Gegenstueck zur Rechnung: Kindseite (anlage.aufstellung = …). Heute schon gruen.

    append/extend ueber a.anlagen setzt am Kind weder Beziehung noch FK, weil die
    Parent-relationship kein back_populates hat (aufstellung.py) — ausserhalb D-3.
    """
    a = orm_aufstellung(
        status=status,
        ausstellungsdatum=date(2026, 10, 1),
        anlagen=[orm_anlage()],
    )
    pg_session.add(a)
    pg_session.commit()
    neu = orm_anlage("zahlungsbericht", sha256="c" * 64)
    neu.aufstellung = a
    pg_session.add(neu)
    with pytest.raises(AufstellungStateError):
        pg_session.commit()
    pg_session.rollback()


def test_kreuz_anhaengen_an_finalisierten_beleg_gleiche_ablehnung(pg_session):
    """Derselbe Verstoss (Anhaengen) an Rechnung und Aufstellung: beide lehnen ab."""
    inv = _invoice_with_item(pg_session, status="issued")
    _position_anhaengen(inv, "append")
    with pytest.raises(InvoiceStateError):
        pg_session.commit()
    pg_session.rollback()

    a = orm_aufstellung(
        status="issued",
        ausstellungsdatum=date(2026, 10, 1),
        anlagen=[orm_anlage()],
    )
    pg_session.add(a)
    pg_session.commit()
    neu = orm_anlage("zahlungsbericht", sha256="c" * 64)
    neu.aufstellung = a
    pg_session.add(neu)
    with pytest.raises(AufstellungStateError):
        pg_session.commit()
    pg_session.rollback()


def test_kreuz_forward_only_umdatieren_gleiche_ablehnung(pg_session):
    """Forward-only-Vermerk umdatieren: Rechnung und Aufstellung lehnen gleich ab."""
    inv = _invoice_with_item(pg_session, status="issued")
    alt = datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)
    inv.datev_sent_at = alt
    pg_session.commit()
    inv.datev_sent_at = alt + timedelta(hours=1)
    with pytest.raises(InvoiceStateError):
        pg_session.commit()
    pg_session.rollback()

    a = orm_aufstellung(
        status="issued",
        ausstellungsdatum=date(2026, 10, 1),
        anlagen=[orm_anlage()],
    )
    pg_session.add(a)
    pg_session.commit()
    a.datev_sent_at = alt
    pg_session.commit()
    a.datev_sent_at = alt + timedelta(hours=1)
    with pytest.raises(AufstellungStateError):
        pg_session.commit()
    pg_session.rollback()
