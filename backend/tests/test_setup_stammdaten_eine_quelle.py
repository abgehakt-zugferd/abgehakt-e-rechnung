"""D-5: Ersteinrichtung prueft und speichert Firmendaten wie die Firmenmaske.

Naht: POST /setup (und Kreuzprobe POST /settings/firma). USt-IdNr., Bank und Land
laufen ueber dieselben Bausteine wie die Einstellungen; alle Fehler auf einmal.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app
from app.models.company import Company
from tests.helpers.formular_html import assert_feldfehler
from tests.probe_daten import (
    IBAN_FIRMA_PROBE,
    STEUER_PROBE_ELF,
    UST_DE_PROBE,
)
from tests.test_setup_wizard import FORMULAR, _uneingerichtet

UST_ZU_KURZ = "DE" + "12345678"
UST_KLEIN_MIT_LEER = "de " + "123456789"
IBAN_FALSCH = "DE00PROBE0000000000000"
HINWEIS_UST = "entspricht nicht dem Format"
HINWEIS_IBAN = "IBAN-Pruefziffer ist ungueltig"
HINWEIS_LAND = "Bitte ein Land wählen"


def _client(pg_session):
    app.dependency_overrides[get_db] = lambda: pg_session
    return TestClient(app, follow_redirects=False)


def _firma(pg_session) -> Company:
    pg_session.expire_all()
    return pg_session.query(Company).filter(Company.id == 1).one()


def _setup(pg_session, **over):
    daten = dict(FORMULAR, **over)
    try:
        return _client(pg_session).post("/setup", data=daten)
    finally:
        app.dependency_overrides.clear()


def test_ust_id_zu_kurz_lehnt_einrichtung_ab_wie_maske(pg_session):
    """(a) Zu kurze USt-IdNr.: 400, Maskenmeldung, nichts gespeichert, offen."""
    _uneingerichtet(pg_session)
    vorher = _firma(pg_session)
    assert vorher.setup_completed_at is None
    assert vorher.vat_id in (None, "")

    r = _setup(pg_session, vat_id=UST_ZU_KURZ, tax_number=STEUER_PROBE_ELF)

    assert r.status_code == 400
    assert HINWEIS_UST in r.text
    firma = _firma(pg_session)
    assert firma.setup_completed_at is None
    assert firma.vat_id in (None, "")
    assert firma.name in (None, "", vorher.name)


def test_ust_id_wird_wie_maske_normalisiert_gespeichert(pg_session):
    """(b) Klein/Leerzeichen: gespeichert wie ust_id_maske.uebernehmen."""
    _uneingerichtet(pg_session)

    r = _setup(
        pg_session,
        vat_id=UST_KLEIN_MIT_LEER,
        tax_number=STEUER_PROBE_ELF,
        bank_iban=IBAN_FIRMA_PROBE,
    )

    assert r.status_code == 303, r.text[:500]
    firma = _firma(pg_session)
    assert firma.setup_completed_at is not None
    assert firma.vat_id == UST_DE_PROBE


def test_zwei_fehler_gleichzeitig_in_der_antwort(pg_session):
    """(c) IBAN und Land: beide Meldungen, Einrichtung bleibt offen."""
    _uneingerichtet(pg_session)

    r = _setup(
        pg_session,
        bank_iban=IBAN_FALSCH,
        country="",
        tax_number=STEUER_PROBE_ELF,
    )

    assert r.status_code == 400
    assert HINWEIS_IBAN in r.text
    assert HINWEIS_LAND in r.text
    assert _firma(pg_session).setup_completed_at is None


def test_kreuz_ust_meldung_einrichtung_gleich_firmenmaske(pg_session):
    """(d) Derselbe ungueltige Wert: gleiche Meldung in Setup und Maske."""
    _uneingerichtet(pg_session)
    setup = _setup(pg_session, vat_id=UST_ZU_KURZ, tax_number=STEUER_PROBE_ELF)
    assert setup.status_code == 400
    assert HINWEIS_UST in setup.text

    # Firmenmaske braucht eine eingerichtete Firma; Stammfelder aus FORMULAR.
    firma = _firma(pg_session)
    firma.setup_completed_at = datetime(2026, 7, 1, tzinfo=timezone.utc)
    firma.name = FORMULAR["name"]
    firma.address_line1 = FORMULAR["address_line1"]
    firma.zip_code = FORMULAR["zip_code"]
    firma.city = FORMULAR["city"]
    firma.country = "DE"
    firma.rechtsform = FORMULAR["rechtsform"]
    firma.tax_number = STEUER_PROBE_ELF
    firma.payment_terms_default = "Zahlbar ohne Abzug."
    firma.payment_terms_default_en = "Payable without deduction."
    pg_session.commit()

    maske_daten = {
        "name": firma.name,
        "address_line1": firma.address_line1,
        "address_line2": "",
        "zip_code": firma.zip_code,
        "city": firma.city,
        "country": "DE",
        "tax_number": STEUER_PROBE_ELF,
        "vat_id": UST_ZU_KURZ,
        "rechtsform": firma.rechtsform,
        "invoice_prefix": "RE",
        "payment_terms_default": firma.payment_terms_default,
        "payment_terms_default_en": firma.payment_terms_default_en,
        "kst_satz_percent": "15.0",
        "soli_auf_kst_percent": "5.5",
        "gewerbe_hebesatz": "400",
        "email": "",
        "phone": "",
        "contact_name": "",
        "bank_iban": "",
        "bank_bic": "",
        "bank_name": "",
        "sitz": "",
        "registergericht": "",
        "registernummer": "",
        "vertretung": "",
        "aufsichtsrat_vorsitz": "",
    }
    app.dependency_overrides[get_db] = lambda: pg_session
    try:
        maske = TestClient(app, follow_redirects=False).post(
            "/settings/firma", data=maske_daten,
        )
    finally:
        app.dependency_overrides.clear()

    assert maske.status_code == 400
    assert_feldfehler(maske.text, "vat_id", HINWEIS_UST)
    # Gleiche Kernmeldung wie in der Einrichtung.
    assert HINWEIS_UST in setup.text
