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
    """Eine neue Position an die Rechnung haengen: genau ein Weg je Aufruf."""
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


def _anlage_anhaengen(a, weg: str):
    """Eine neue Anlage an die Aufstellung haengen: genau ein Weg je Aufruf."""
    neu = orm_anlage("zahlungsbericht", sha256="c" * 64)
    if weg == "append":
        a.anlagen.append(neu)
    elif weg == "extend":
        a.anlagen.extend([neu])
    elif weg == "kindseite":
        neu.aufstellung = a
        return neu
    else:
        raise AssertionError(f"unbekannter Anhaenge-Weg: {weg}")
    return neu


@pytest.mark.parametrize("status", ["issued", "cancelled"])
@pytest.mark.parametrize("weg", ["append", "kindseite", "extend"])
def test_anlage_an_finalisierte_aufstellung_anhaengen_abgewiesen(pg_session, status, weg):
    """Gegenstueck zur Rechnung: Anhaengen ueber append/extend/Kindseite sperren.

    Ohne back_populates am Parent setzt append/extend am Kind weder Beziehung
    noch FK vor dem Flush; die Sperre muss trotzdem greifen (GoBD, D-3).
    """
    a = orm_aufstellung(
        status=status,
        ausstellungsdatum=date(2026, 10, 1),
        anlagen=[orm_anlage()],
    )
    pg_session.add(a)
    pg_session.commit()
    neu = _anlage_anhaengen(a, weg)
    if weg == "kindseite":
        pg_session.add(neu)
    with pytest.raises(AufstellungStateError):
        pg_session.commit()
    pg_session.rollback()


def test_anlage_an_entwurf_anhaengen_erlaubt(pg_session):
    """Kontrollfall: an draft darf eine Anlage angehaengt werden."""
    a = orm_aufstellung(anlagen=[orm_anlage()])
    pg_session.add(a)
    pg_session.commit()
    _anlage_anhaengen(a, "append")
    pg_session.commit()
    assert len(a.anlagen) == 2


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
    _anlage_anhaengen(a, "append")
    with pytest.raises(AufstellungStateError):
        pg_session.commit()
    pg_session.rollback()


def _position_umhaengen(ziel, pos, weg: str):
    """Bestehende Position auf Ziel-Rechnung umhaengen: genau ein Weg je Aufruf."""
    if weg == "append":
        ziel.items.append(pos)
    elif weg == "kindseite":
        pos.invoice = ziel
    else:
        raise AssertionError(f"unbekannter Umhaenge-Weg: {weg}")


def _anlage_umhaengen(ziel, anlage, weg: str):
    """Bestehende Anlage auf Ziel-Aufstellung umhaengen: genau ein Weg je Aufruf."""
    if weg == "append":
        ziel.anlagen.append(anlage)
    elif weg == "kindseite":
        anlage.aufstellung = ziel
    elif weg == "fk":
        anlage.aufstellung_id = ziel.id
    else:
        raise AssertionError(f"unbekannter Umhaenge-Weg: {weg}")


@pytest.mark.parametrize("status", ["issued", "paid", "cancelled"])
@pytest.mark.parametrize("weg", ["kindseite", "append"])
def test_position_von_entwurf_in_finalisierte_rechnung_umhaengen_abgewiesen(
    pg_session, status, weg,
):
    """D-3 Folge: Umhaengen IN finalisierte Rechnung muss scheitern (beide Wege)."""
    entwurf = _invoice_with_item(pg_session, status="draft")
    final = _invoice_with_item(pg_session, status=status)
    pos = entwurf.items[0]
    _position_umhaengen(final, pos, weg)
    with pytest.raises(InvoiceStateError):
        pg_session.commit()
    pg_session.rollback()


def test_position_zwischen_entwuerfen_umhaengen_erlaubt(pg_session):
    """Kontrollfall: ohne finalisierte Seite bleibt Umhaengen erlaubt."""
    quelle = _invoice_with_item(pg_session, status="draft")
    ziel = _invoice_with_item(pg_session, status="draft")
    pos = quelle.items[0]
    _position_umhaengen(ziel, pos, "kindseite")
    pg_session.commit()
    assert pos.invoice_id == ziel.id


def _anlage_an_entwurf_mit_freier_quelle(pg_session):
    """Quelle mit abrechnungsbericht; zusaetzliche zahlungsbericht-Anlage zum Verschieben."""
    quelle = orm_aufstellung(anlagen=[orm_anlage()])
    pg_session.add(quelle)
    pg_session.commit()
    anlage = orm_anlage("zahlungsbericht", sha256="d" * 64)
    anlage.aufstellung = quelle
    pg_session.add(anlage)
    pg_session.commit()
    return quelle, anlage


@pytest.mark.parametrize("status", ["issued", "cancelled"])
@pytest.mark.parametrize("weg", ["kindseite", "append", "fk"])
def test_anlage_von_entwurf_in_finalisierte_aufstellung_umhaengen_abgewiesen(
    pg_session, status, weg,
):
    """Gegenstueck: Anlage vom Entwurf auf gestellte/stornierte Aufstellung."""
    _quelle, anlage = _anlage_an_entwurf_mit_freier_quelle(pg_session)
    ziel = orm_aufstellung(
        status=status,
        ausstellungsdatum=date(2026, 10, 1),
        anlagen=[orm_anlage()],
    )
    pg_session.add(ziel)
    pg_session.commit()
    _anlage_umhaengen(ziel, anlage, weg)
    with pytest.raises(AufstellungStateError):
        pg_session.commit()
    pg_session.rollback()


def test_anlage_zwischen_entwuerfen_umhaengen_erlaubt(pg_session):
    """Kontrollfall: Anlage zwischen zwei Entwuerfen umhaengen bleibt erlaubt."""
    _quelle, anlage = _anlage_an_entwurf_mit_freier_quelle(pg_session)
    ziel = orm_aufstellung(anlagen=[orm_anlage()])
    pg_session.add(ziel)
    pg_session.commit()
    _anlage_umhaengen(ziel, anlage, "append")
    pg_session.commit()
    assert anlage.aufstellung_id == ziel.id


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


# Fallmatrix aus der Durchsicht (smell-digger D-3): FK an BESTEHENDER Position
# und Herausloesen per Collection; beide veraendern einen finalisierten Beleg.

@pytest.mark.parametrize("status", ["issued", "paid", "cancelled"])
def test_bestehende_position_per_fk_in_finalisierte_rechnung_umhaengen_abgewiesen(
    pg_session, status,
):
    entwurf = _invoice_with_item(pg_session, status="draft")
    final = _invoice_with_item(pg_session, status=status)
    entwurf.items[0].invoice_id = final.id
    with pytest.raises(InvoiceStateError):
        pg_session.commit()
    pg_session.rollback()


@pytest.mark.parametrize("status", ["issued", "paid", "cancelled"])
def test_position_aus_finalisierter_rechnung_herausloesen_abgewiesen(pg_session, status):
    final = _invoice_with_item(pg_session, status=status)
    final.items.remove(final.items[0])
    with pytest.raises(InvoiceStateError):
        pg_session.commit()
    pg_session.rollback()


def test_finalisieren_im_selben_flush_sperrt_eigene_positionen_nicht(pg_session):
    """Massgeblich ist der Status-Stand vor diesem Flush, nicht der im Speicher:
    wer draft -> issued setzt und im selben Flush die Positionen noch anfasst,
    erstellt den Beleg noch (Storno finalisieren, test_auftragsschluessel)."""
    inv = _invoice_with_item(pg_session, status="draft")
    pos = inv.items[0]
    assert pos.invoice is inv  # Ziel geladen: genau der Zweig, der den Status liest
    inv.status = "issued"
    pos.description = "Beim Finalisieren angepasst"
    pg_session.commit()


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
