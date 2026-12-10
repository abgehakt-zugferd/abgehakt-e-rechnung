"""Abrechnungsauftrag: Kundenvorgabe steuert document_language und Zahlungstext.

Nur die Sprache (Festlegung 15 wie beim Rechnungsauftrag). Kopf-, Fuss- und
Zahlungshinweis des Kunden bleiben hier aussen vor.
"""
from datetime import date

from tests.test_abrechnungsauftrag_wirkung import (
    PARTNER_A,
    _kunde,
    _urteil,
    entwuerfe_anlegen,
)


def test_kunden_belegsprache_en_setzt_entwurf_und_zahlungstext(pg_session):
    kunde = _kunde(pg_session, PARTNER_A)
    kunde.belegsprache_vorgabe = "en"
    # Kundentexte sind gesetzt, duerfen aber nicht in den Gutschrift-Entwurf.
    kunde.kopftext = "Kopf vom Kunden"
    kunde.fusstext = "Fuss vom Kunden"
    kunde.zahlungshinweis = "Hinweis vom Kunden"
    pg_session.flush()

    entwurf = entwuerfe_anlegen(pg_session, _urteil())[0]
    pg_session.flush()

    assert entwurf.document_language == "en"
    assert entwurf.payment_terms == (
        "The amount will be transferred by 2026-09-17."
    )
    assert entwurf.kopftext is None
    assert entwurf.fusstext is None
    assert entwurf.payment_terms != "Hinweis vom Kunden"
    # Faelligkeit aus Ausstellung 2026-09-03 + 14 Tage bleibt unveraendert.
    assert entwurf.due_date == date(2026, 9, 17)


def test_ohne_belegsprache_vorgabe_bleibt_entwurf_deutsch(pg_session):
    kunde = _kunde(pg_session, PARTNER_A)
    assert kunde.belegsprache_vorgabe is None

    entwurf = entwuerfe_anlegen(pg_session, _urteil())[0]
    pg_session.flush()

    assert entwurf.document_language == "de"
    assert entwurf.payment_terms == (
        "Der Betrag wird bis 17.09.2026 überwiesen."
    )
