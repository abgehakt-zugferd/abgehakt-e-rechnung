"""Anschrift-Pflichtfelder serverseitig (329-7).

Naht: POST /customers/neu, /customers/{id}/bearbeiten, /settings/firma
(TestClient, pg_session). Messung am HTML (aria-invalid/aria-describedby)
und an der DB. Leerzeichen allein duerfen Name/Anschrift nicht speichern.
"""
from __future__ import annotations

import pytest

from app.models.company import Company
from app.models.customer import Customer
from tests.factories import orm_customer
from tests.helpers.formular_html import assert_feldfehler
from tests.probe_daten import (
    HRB_PROBE,
    IBAN_FIRMA_PROBE,
    IBAN_PROBE,
    STEUER_PROBE_ZEHN,
    UST_DE_PROBE,
    UST_DE_PROBE_2,
)

PFLICHTFELDER = ("name", "address_line1", "zip_code", "city")
HINWEIS = "Pflichtangabe auf Rechnungen, bitte ausfüllen."
LEER = "   "


def _kunde_daten(**over):
    daten = {
        "customer_number": "K-329-AN",
        "name": "Probe Anschrift GmbH",
        "address_line1": "Probeweg 1",
        "address_line2": "",
        "zip_code": "80331",
        "city": "Muenchen",
        "country": "DE",
        "vat_id": UST_DE_PROBE,
        "tax_number": STEUER_PROBE_ZEHN,
        "ust_status": "ungeklaert",
        "email": "",
        "phone": "",
        "cc_emails": "",
        "notes": "",
        "bank_iban": IBAN_PROBE,
        "bank_bic": "",
        "bank_name": "",
        "auftrag_steuer": "",
        "kopftext": "",
        "fusstext": "",
        "zahlungshinweis": "",
        "belegsprache_vorgabe": "",
        "is_active": "1",
    }
    daten.update(over)
    return daten


def _firma_daten(**over):
    daten = {
        "name": "Probe Firma Neu GmbH",
        "address_line1": "Neustrasse 9",
        "address_line2": "",
        "zip_code": "80331",
        "city": "Muenchen",
        "country": "DE",
        "rechtsform": "gmbh",
        "registergericht": "Amtsgericht Muenchen",
        "registernummer": HRB_PROBE,
        "sitz": "Muenchen",
        "vertretung": "Probe Vertretung",
        "aufsichtsrat_vorsitz": "",
        "tax_number": STEUER_PROBE_ZEHN,
        "vat_id": UST_DE_PROBE_2,
        "kst_satz_percent": "15",
        "soli_auf_kst_percent": "5.5",
        "gewerbe_hebesatz": "400",
        "email": "firma@probe.test",
        "phone": "",
        "contact_name": "",
        "bank_iban": IBAN_FIRMA_PROBE,
        "bank_bic": "BYLADEM1001",
        "bank_name": "Probebank",
        "invoice_prefix": "RE",
        "invoice_year_in_number": "on",
        "payment_terms_default": "Zahlbar in 14 Tagen.",
        "payment_terms_default_en": "Payable within 14 days.",
    }
    daten.update(over)
    return daten


def _bestandskunde(pg_session, **over):
    kw = dict(
        customer_number="K-329-B",
        name="Probe Bestand Anschrift GmbH",
        address_line1="Altweg 1",
        zip_code="10115",
        city="Berlin",
        country="DE",
        vat_id=UST_DE_PROBE,
        tax_number=STEUER_PROBE_ZEHN,
        bank_iban=IBAN_PROBE,
        is_active=True,
    )
    kw.update(over)
    kunde = orm_customer(**kw)
    pg_session.add(kunde)
    pg_session.commit()
    pg_session.refresh(kunde)
    return kunde


def _firma(pg_session) -> Company:
    pg_session.expire_all()
    return pg_session.query(Company).filter(Company.id == 1).one()


@pytest.mark.parametrize("feld", PFLICHTFELDER)
def test_kunde_anlegen_leerraum_feldfehler_kein_kunde(client, pg_session, feld):
    nummer = f"K-329-A-{feld}"
    daten = _kunde_daten(customer_number=nummer, **{feld: LEER})
    r = client.post("/customers/neu", data=daten)
    assert r.status_code == 200
    assert_feldfehler(r.text, feld, HINWEIS)
    pg_session.expire_all()
    assert pg_session.query(Customer).filter(
        Customer.customer_number == nummer,
    ).count() == 0


@pytest.mark.parametrize("feld", PFLICHTFELDER)
def test_kunde_bearbeiten_leerraum_feldfehler_db_unveraendert(
    client, pg_session, feld,
):
    kunde = _bestandskunde(pg_session, customer_number=f"K-329-E-{feld}")
    alt_name = kunde.name
    daten = _kunde_daten(
        customer_number=kunde.customer_number,
        **{feld: LEER},
    )
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    assert_feldfehler(r.text, feld, HINWEIS)
    pg_session.expire_all()
    geladen = pg_session.query(Customer).filter(Customer.id == kunde.id).one()
    assert geladen.name == alt_name
    assert geladen.address_line1 == "Altweg 1"
    assert geladen.zip_code == "10115"
    assert geladen.city == "Berlin"


@pytest.mark.parametrize("feld", PFLICHTFELDER)
def test_firma_leerraum_feldfehler_alter_name_bleibt(client, pg_session, feld):
    firma = _firma(pg_session)
    alter_name = firma.name
    daten = _firma_daten(**{feld: LEER})
    r = client.post("/settings/firma", data=daten)
    assert r.status_code == 200
    assert_feldfehler(r.text, feld, HINWEIS)
    pg_session.expire_all()
    assert _firma(pg_session).name == alter_name


def test_kunde_anlegen_gueltig_speichert(client, pg_session):
    daten = _kunde_daten(customer_number="K-329-OK")
    r = client.post("/customers/neu", data=daten)
    assert r.status_code == 303
    pg_session.expire_all()
    geladen = pg_session.query(Customer).filter(
        Customer.customer_number == "K-329-OK",
    ).one()
    assert geladen.name == "Probe Anschrift GmbH"
    assert geladen.address_line1 == "Probeweg 1"
    assert geladen.zip_code == "80331"
    assert geladen.city == "Muenchen"


def test_firma_gueltig_speichert(client, pg_session):
    daten = _firma_daten()
    r = client.post("/settings/firma", data=daten)
    assert r.status_code in (303, 302)
    pg_session.expire_all()
    firma = _firma(pg_session)
    assert firma.name == "Probe Firma Neu GmbH"
    assert firma.address_line1 == "Neustrasse 9"
    assert firma.zip_code == "80331"
    assert firma.city == "Muenchen"
