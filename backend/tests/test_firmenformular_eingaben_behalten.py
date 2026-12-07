"""Firmenmaske: Eingaben behalten, alle Fehler auf einmal (323-1b).

Naht: GET /settings und POST /settings/firma (TestClient, pg_session).
Messung am HTML (value/selected/textarea, aria-describedby, Sprunglinks), nicht an
Kontextvariablen. Bei Fehler: Firma unmodifiziert (Sitzung und DB).
Firma aus conftest: DE123456789. Testdaten nur aus probe_daten/conftest.
"""
from __future__ import annotations

from app.models.company import Company
from tests.factories import orm_customer
from tests.helpers.kundenmaske_html import (
    assert_feldfehler,
    input_value,
    selected,
    tag_mit_id,
    textarea,
)
from tests.probe_daten import (
    HRB_PROBE,
    IBAN_FIRMA_PROBE,
    IBAN_PROBE,
    STEUER_PROBE_ZEHN,
    UST_DE_PROBE,
    UST_DE_PROBE_2,
)

UST_FALSCH = "DE" + "12345678"
IBAN_FALSCH = "DE00PROBE0000000000000"
HINWEIS_IBAN = "IBAN-Pruefziffer ist ungueltig"
HINWEIS_PRAEFIX = "Dateinamens im Archiv"
HINWEIS_RECHTSFORM = "Bitte die Rechtsform wählen"
HINWEIS_ZAHLUNG = "Deutsche und englische Standard-Zahlungsbedingungen sind Pflichtfelder."
HINWEIS_UST = "entspricht nicht dem Format"

# Felder, die _volle_eingabe gegen den Bestand aendert und die im HTML messbar sind.
_TEXT = (
    "name", "address_line1", "address_line2", "zip_code", "city",
    "registergericht", "registernummer", "sitz", "vertretung", "aufsichtsrat_vorsitz",
    "tax_number", "vat_id", "kst_satz_percent", "soli_auf_kst_percent",
    "email", "phone", "contact_name", "bank_iban", "bank_bic", "bank_name",
    "invoice_prefix",
)
_AREAS = ("payment_terms_default", "payment_terms_default_en")
_SELECTS = ("country", "rechtsform")
_NUMBERS = ("gewerbe_hebesatz",)


def _firma(pg_session) -> Company:
    pg_session.expire_all()
    return pg_session.query(Company).filter(Company.id == 1).one()


def _snapshot(firma: Company) -> dict:
    return {
        "name": firma.name,
        "address_line1": firma.address_line1,
        "address_line2": firma.address_line2,
        "zip_code": firma.zip_code,
        "city": firma.city,
        "country": firma.country,
        "rechtsform": firma.rechtsform,
        "registergericht": firma.registergericht,
        "registernummer": firma.registernummer,
        "sitz": firma.sitz,
        "vertretung": firma.vertretung,
        "aufsichtsrat_vorsitz": firma.aufsichtsrat_vorsitz,
        "tax_number": firma.tax_number,
        "vat_id": firma.vat_id,
        "kst_satz_percent": firma.kst_satz_percent,
        "soli_auf_kst_percent": firma.soli_auf_kst_percent,
        "gewerbe_hebesatz": firma.gewerbe_hebesatz,
        "email": firma.email,
        "phone": firma.phone,
        "contact_name": firma.contact_name,
        "bank_iban": firma.bank_iban,
        "bank_bic": firma.bank_bic,
        "bank_name": firma.bank_name,
        "invoice_prefix": firma.invoice_prefix,
        "invoice_year_in_number": firma.invoice_year_in_number,
        "payment_terms_default": firma.payment_terms_default,
        "payment_terms_default_en": firma.payment_terms_default_en,
    }


def _assert_firma_unveraendert(pg_session, firma, snap: dict):
    assert not pg_session.is_modified(firma)
    assert firma not in pg_session.dirty
    for feld, wert in snap.items():
        assert getattr(firma, feld) == wert, feld


def _volle_eingabe(**over):
    """Alle Formularfelder geaendert gegen den conftest-Bestand; optional ein Fehlerwert."""
    daten = {
        "name": "Probe Neu Handwerk GmbH",
        "address_line1": "Neustrasse 9",
        "address_line2": "Hinterhaus",
        "zip_code": "80331",
        "city": "Muenchen",
        "country": "AT",
        "rechtsform": "ag",
        "registergericht": "Amtsgericht Muenchen",
        "registernummer": HRB_PROBE,
        "sitz": "Muenchen",
        "vertretung": "Probe Vorstaendin",
        "aufsichtsrat_vorsitz": "Probe Aufsicht",
        "tax_number": "23/456/78901",
        "vat_id": UST_DE_PROBE_2,
        "kst_satz_percent": "15,0",
        "soli_auf_kst_percent": "5,5",
        "gewerbe_hebesatz": "490",
        "email": "firma-neu@probe.test",
        "phone": "089999",
        "contact_name": "Probe Kontakt",
        "bank_iban": IBAN_FIRMA_PROBE,
        "bank_bic": "BYLADEM1001",
        "bank_name": "Neubank",
        "invoice_prefix": "RG-2026",
        "invoice_year_in_number": "on",
        "payment_terms_default": "Zahlbar in 21 Tagen.",
        "payment_terms_default_en": "Payable within 21 days.",
    }
    daten.update(over)
    return daten


def _assert_eingaben_im_html(html: str, daten: dict, *, ohne: set[str]):
    for feld in _TEXT:
        if feld in ohne:
            continue
        assert input_value(html, feld) == daten[feld], feld
    for feld in _AREAS:
        if feld in ohne:
            continue
        assert textarea(html, feld) == daten[feld], feld
    for feld in _SELECTS:
        if feld in ohne:
            continue
        assert selected(html, feld) == daten[feld], feld
    for feld in _NUMBERS:
        if feld in ohne:
            continue
        assert input_value(html, feld) == str(daten[feld]), feld


def test_iban_fehler_behaelt_alle_anderen_eingaben(client, pg_session):
    firma = _firma(pg_session)
    snap = _snapshot(firma)
    daten = _volle_eingabe(bank_iban=IBAN_FALSCH)
    r = client.post("/settings/firma", data=daten)
    assert r.status_code == 200
    assert HINWEIS_IBAN in r.text
    _assert_eingaben_im_html(r.text, daten, ohne={"bank_iban"})
    assert input_value(r.text, "bank_iban") == IBAN_FALSCH
    _assert_firma_unveraendert(pg_session, firma, snap)


def test_praefix_mit_slash_behaelt_alle_anderen_eingaben(client, pg_session):
    firma = _firma(pg_session)
    snap = _snapshot(firma)
    daten = _volle_eingabe(invoice_prefix="RE/2026")
    r = client.post("/settings/firma", data=daten)
    assert r.status_code == 200
    assert HINWEIS_PRAEFIX in r.text
    _assert_eingaben_im_html(r.text, daten, ohne={"invoice_prefix"})
    assert input_value(r.text, "invoice_prefix") == "RE/2026"
    _assert_firma_unveraendert(pg_session, firma, snap)


def test_rechtsform_leer_behaelt_alle_anderen_eingaben(client, pg_session):
    firma = _firma(pg_session)
    snap = _snapshot(firma)
    daten = _volle_eingabe(rechtsform="")
    r = client.post("/settings/firma", data=daten)
    assert r.status_code == 200
    assert HINWEIS_RECHTSFORM in r.text
    _assert_eingaben_im_html(r.text, daten, ohne={"rechtsform"})
    _assert_firma_unveraendert(pg_session, firma, snap)


def test_zahlung_en_leer_behaelt_alle_anderen_eingaben(client, pg_session):
    firma = _firma(pg_session)
    snap = _snapshot(firma)
    daten = _volle_eingabe(payment_terms_default_en="")
    r = client.post("/settings/firma", data=daten)
    assert r.status_code == 200
    assert HINWEIS_ZAHLUNG in r.text
    _assert_eingaben_im_html(r.text, daten, ohne={"payment_terms_default_en"})
    assert textarea(r.text, "payment_terms_default_en") == ""
    _assert_firma_unveraendert(pg_session, firma, snap)


def test_ust_ungueltig_behaelt_alle_anderen_eingaben(client, pg_session):
    firma = _firma(pg_session)
    snap = _snapshot(firma)
    daten = _volle_eingabe(vat_id=UST_FALSCH)
    r = client.post("/settings/firma", data=daten)
    assert r.status_code == 200
    assert HINWEIS_UST in r.text
    _assert_eingaben_im_html(r.text, daten, ohne={"vat_id"})
    assert input_value(r.text, "vat_id") == UST_FALSCH
    _assert_firma_unveraendert(pg_session, firma, snap)


def test_zwei_fehler_beide_am_feld_sprunglinks_autofokus(client, pg_session):
    firma = _firma(pg_session)
    snap = _snapshot(firma)
    daten = _volle_eingabe(bank_iban=IBAN_FALSCH, payment_terms_default_en="")
    r = client.post("/settings/firma", data=daten)
    assert r.status_code == 200
    assert_feldfehler(r.text, "bank_iban", HINWEIS_IBAN)
    assert_feldfehler(r.text, "payment_terms_default_en", HINWEIS_ZAHLUNG)
    assert "autofocus" in tag_mit_id(r.text, "bank_iban")
    assert "autofocus" not in tag_mit_id(r.text, "payment_terms_default_en")
    _assert_eingaben_im_html(
        r.text, daten, ohne={"bank_iban", "payment_terms_default_en"},
    )
    _assert_firma_unveraendert(pg_session, firma, snap)


def test_get_zeigt_gespeicherte_werte(client, pg_session):
    firma = _firma(pg_session)
    r = client.get("/settings/")
    assert r.status_code == 200
    assert input_value(r.text, "name") == firma.name
    assert input_value(r.text, "vat_id") == UST_DE_PROBE
    assert input_value(r.text, "invoice_prefix") == "RE"
    assert selected(r.text, "country") == "DE"
    assert selected(r.text, "rechtsform") == "gmbh"
    assert textarea(r.text, "payment_terms_default") == firma.payment_terms_default


def test_kreuz_iban_fehler_kunde_und_firma_gleiche_markierung(client, pg_session):
    """Derselbe IBAN-Fehler: gleiche Attribute und Meldungs-id-Form ueber dasselbe Partial."""
    kunde = orm_customer(
        customer_number="K-323-B",
        name="Probe Kreuz GmbH",
        address_line1="Altweg 1",
        zip_code="10115",
        city="Berlin",
        country="DE",
        vat_id=UST_DE_PROBE,
        tax_number=STEUER_PROBE_ZEHN,
        bank_iban=IBAN_PROBE,
        is_active=True,
    )
    pg_session.add(kunde)
    pg_session.commit()
    pg_session.refresh(kunde)

    kunden_daten = {
        "customer_number": kunde.customer_number,
        "name": kunde.name,
        "address_line1": kunde.address_line1,
        "address_line2": "",
        "zip_code": kunde.zip_code,
        "city": kunde.city,
        "country": "DE",
        "vat_id": UST_DE_PROBE,
        "tax_number": STEUER_PROBE_ZEHN,
        "ust_status": "ungeklaert",
        "email": "",
        "phone": "",
        "cc_emails": "",
        "notes": "",
        "bank_iban": IBAN_FALSCH,
        "bank_bic": "",
        "bank_name": "",
        "auftrag_steuer": "",
        "kopftext": "",
        "fusstext": "",
        "zahlungshinweis": "",
        "belegsprache_vorgabe": "",
        "is_active": "1",
    }
    k = client.post(f"/customers/{kunde.id}/bearbeiten", data=kunden_daten)
    f = client.post("/settings/firma", data=_volle_eingabe(bank_iban=IBAN_FALSCH))
    assert k.status_code == 200 and f.status_code == 200
    assert_feldfehler(k.text, "bank_iban", HINWEIS_IBAN)
    assert_feldfehler(f.text, "bank_iban", HINWEIS_IBAN)
    ka = tag_mit_id(k.text, "bank_iban")
    fa = tag_mit_id(f.text, "bank_iban")
    assert ka.get("aria-invalid") == fa.get("aria-invalid") == "true"
    assert ka.get("aria-describedby") == fa.get("aria-describedby") == "bank_iban-fehler"
