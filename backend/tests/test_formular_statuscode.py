"""Abgelehnte Formulare antworten einheitlich mit 400 (#327).

Naht: GET/POST der Masken (Kunde, Firma, Rechnung bearbeiten, Einrichtung)
ueber TestClient. Ohne Fehler 200; bei Pruef-/Eingabefehler 400 und Formularbody.
"""
from __future__ import annotations

import json
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import text

from app.models.company import Company
from app.models.customer import Customer
from app.models.invoice import Invoice, InvoiceItem
from tests.factories import orm_customer
from tests.probe_daten import (
    HRB_PROBE,
    IBAN_FIRMA_PROBE,
    IBAN_PROBE,
    STEUER_PROBE_ZEHN,
    UST_DE_PROBE,
)

IBAN_FALSCH = "DE00PROBE0000000000000"


def _kunde(pg_session, **over):
    kw = dict(
        customer_number="K-327",
        name="Probe Status GmbH",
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
    k = orm_customer(**kw)
    pg_session.add(k)
    pg_session.commit()
    pg_session.refresh(k)
    return k


def _kunden_post(**over):
    daten = {
        "customer_number": "K-327-NEU",
        "name": "Probe Neu GmbH",
        "address_line1": "Neustrasse 9",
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


def _firma_post(**over):
    daten = {
        "name": "Probe Neu Handwerk GmbH",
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
        "vat_id": UST_DE_PROBE,
        "kst_satz_percent": "15,0",
        "soli_auf_kst_percent": "5,5",
        "gewerbe_hebesatz": "400",
        "email": "",
        "phone": "",
        "contact_name": "",
        "bank_iban": IBAN_FIRMA_PROBE,
        "bank_bic": "",
        "bank_name": "",
        "invoice_prefix": "RE",
        "invoice_year_in_number": "on",
        "payment_terms_default": "Zahlbar in 14 Tagen.",
        "payment_terms_default_en": "Payable within 14 days.",
    }
    daten.update(over)
    return daten


def _entwurf(pg_session, kunde: Customer) -> Invoice:
    inv = Invoice(
        invoice_number=f"RE-{uuid.uuid4().hex[:8]}",
        customer_id=kunde.id,
        issue_date=date(2026, 6, 11),
        due_date=date(2026, 6, 25),
        status="draft",
        currency="EUR",
        zugferd_profile="EN16931",
        tax_category="S",
        net_total=Decimal("100.00"),
        tax_total=Decimal("19.00"),
        gross_total=Decimal("119.00"),
        archive_until=date(2034, 12, 31),
        payment_terms="Zahlbar in 14 Tagen.",
    )
    pg_session.add(inv)
    pg_session.flush()
    pg_session.add(InvoiceItem(
        invoice_id=inv.id, position=1, description="Beratung", unit="Stunde",
        quantity=Decimal("1"), unit_price=Decimal("100"), tax_rate=Decimal("19"),
        net_amount=Decimal("100.00"), tax_amount=Decimal("19.00"),
        gross_amount=Decimal("119.00"),
    ))
    pg_session.commit()
    return inv


def test_kunde_anlegen_get_ohne_fehler_ist_200(client):
    assert client.get("/customers/neu").status_code == 200


def test_kunde_anlegen_prueffehler_ist_400(client, pg_session):
    r = client.post("/customers/neu", data=_kunden_post(bank_iban=IBAN_FALSCH))
    assert r.status_code == 400
    assert "IBAN" in r.text


def test_kunde_bearbeiten_get_ohne_fehler_ist_200(client, pg_session):
    kunde = _kunde(pg_session)
    assert client.get(f"/customers/{kunde.id}/bearbeiten").status_code == 200


def test_kunde_bearbeiten_prueffehler_ist_400(client, pg_session):
    kunde = _kunde(pg_session)
    r = client.post(
        f"/customers/{kunde.id}/bearbeiten",
        data=_kunden_post(
            customer_number=kunde.customer_number, bank_iban=IBAN_FALSCH,
        ),
    )
    assert r.status_code == 400
    assert "IBAN" in r.text


def test_firma_get_ohne_fehler_ist_200(client):
    assert client.get("/settings/").status_code == 200


def test_firma_prueffehler_ist_400(client, pg_session):
    r = client.post("/settings/firma", data=_firma_post(bank_iban=IBAN_FALSCH))
    assert r.status_code == 400
    assert "IBAN" in r.text


def test_rechnung_bearbeiten_get_ohne_fehler_ist_200(client, pg_session):
    kunde = _kunde(pg_session, customer_number="K-327-RE")
    inv = _entwurf(pg_session, kunde)
    assert client.get(f"/invoices/{inv.id}/bearbeiten").status_code == 200


def test_rechnung_bearbeiten_prueffehler_ist_400(client, pg_session):
    kunde = _kunde(pg_session, customer_number="K-327-RE2")
    inv = _entwurf(pg_session, kunde)
    pg_session.execute(text("UPDATE company SET payment_terms_default = ''"))
    pg_session.commit()
    r = client.post(f"/invoices/{inv.id}/bearbeiten", data={
        "customer_id": str(kunde.id),
        "issue_date": "2026-06-11",
        "due_date": "",
        "tax_category": "S",
        "items_json": json.dumps([{
            "description": "Beratung", "unit": "Stunde",
            "quantity": "1", "unit_price": "100", "tax_rate": "19",
        }]),
        "payment_terms": "",
    })
    assert r.status_code == 400
    assert "DUE_DATE_OR_PAYMENT_TERMS_REQUIRED" in r.text


def test_einrichtung_get_ohne_fehler_ist_200(client, pg_session):
    firma = pg_session.query(Company).filter(Company.id == 1).one()
    firma.setup_completed_at = None
    pg_session.commit()
    assert client.get("/setup").status_code == 200


def test_einrichtung_prueffehler_ist_400(client, pg_session):
    firma = pg_session.query(Company).filter(Company.id == 1).one()
    firma.setup_completed_at = None
    pg_session.commit()
    r = client.post("/setup", data={
        "name": "Probe Einrichtung",
        "address_line1": "Weg 1",
        "zip_code": "80331",
        "city": "Muenchen",
        "country": "DE",
        "tax_number": "",
        "vat_id": "",
        "rechtsform": "einzelunternehmen",
    })
    assert r.status_code == 400
    assert 'name="name"' in r.text


def test_kunde_get_mit_unlesbarer_bestands_ust_ist_200(client, pg_session):
    """Anzeige einer schon gespeicherten groben USt-IdNr. ist keine Ablehnung."""
    from app.services.ust_id_pruefung import pruefe_ust_id_format
    unlesbar = "DE" + "123456789/"
    grob = pruefe_ust_id_format(unlesbar)
    assert grob
    kunde = _kunde(pg_session, customer_number="K-327-GET", vat_id=unlesbar)
    r = client.get(f"/customers/{kunde.id}/bearbeiten")
    assert r.status_code == 200
    assert grob in r.text


def test_kunde_get_mit_vies_error_query_ist_200(client, pg_session):
    """Nach Speichern: ?vies_error= ist Auskunft auf dem GET, keine Ablehnung."""
    from urllib.parse import quote
    meldung = "Keine USt-IdNr. zum Pruefen."
    kunde = _kunde(pg_session, customer_number="K-327-VIES")
    r = client.get(
        f"/customers/{kunde.id}/bearbeiten?vies_error={quote(meldung)}",
    )
    assert r.status_code == 200
    assert meldung in r.text


def test_firma_vies_auskunft_nach_speichern_ist_200(client, pg_session):
    """_vies_nach_speichern mit saved=True: Daten sind gespeichert, Status 200."""
    r = client.post(
        "/settings/firma",
        data=_firma_post(vat_id="", danach_vies="1", bestaetigt="1"),
    )
    assert r.status_code == 200
    assert "Keine USt-IdNr. zum Pruefen." in r.text


def test_settings_get_mit_error_query_ist_200(client):
    """Redirect-Ziel /settings/?error=... zeigt Auskunft, lehnt nichts ab.

    Pfad mit Slash: ohne ihn antwortet Starlette 307 auf /settings/.
    """
    from urllib.parse import quote
    meldung = "Keine gültige E-Mail-Adresse: kein-mailadresse"
    r = client.get(f"/settings/?error={quote(meldung)}")
    assert r.status_code == 200
    assert "kein-mailadresse" in r.text
