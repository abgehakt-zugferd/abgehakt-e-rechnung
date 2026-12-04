"""
Reverse Charge (AE) an einen Kunden mit Land ungleich DE, dessen USt-IdNr. ein
Praefix eines anderen Landes traegt (#314, Teil 1). Das ist eine Warnung, kein
Fehler: AE mit deutscher USt-IdNr. ist auch inlaendischer Reverse Charge nach
§ 13b Abs. 2 UStG, etwa an die deutsche Betriebsstaette eines auslaendischen
Unternehmens mit auslaendischer Anschrift. Der Spiegelfall (Land DE, fremdes
Praefix, #275) bleibt ein Fehler und steht in test_finalisieren_ae_inland_sperre.py.

Naht: validate_invoice und POST /invoices/{id}/finalisieren, echtes Postgres,
gepatchte PDF-Pipeline. Alle USt-IdNr. sind erfundene Probewerte.
"""
import html

import pytest

from app.main import app
from app.models.invoice import Invoice
from app.services.validator import validate_invoice
from tests.helpers.finalize_pipeline import cleanup, finalize_with_fake_pipeline
from tests.test_finalisieren_ae_inland_sperre import _ae_entwurf, _firma

CODE = "AE_VAT_ID_COUNTRY_MISMATCH"


def teardown_function():
    app.dependency_overrides.clear()


def _befunde(pg_session, land, ust_id, status="draft"):
    inv = _ae_entwurf(pg_session, land=land, ust_id=ust_id)
    if status != "draft":
        inv.status = status
        pg_session.commit()
    errors, warnings = validate_invoice(inv, _firma(pg_session))
    return inv, errors, warnings


def test_lu_kunde_mit_deutscher_ust_id_warnt_und_nennt_beide_wege(pg_session):
    inv, errors, warnings = _befunde(pg_session, "LU", "DE123456789")
    try:
        assert CODE not in {e.code for e in errors}
        treffer = [w for w in warnings if w.code == CODE]
        assert len(treffer) == 1
        text = treffer[0].message
        assert "§ 13b Abs. 2" in text
        assert "deutsche Umsatzsteuer" in text
        assert treffer[0].field == "customer.vat_id"
    finally:
        cleanup(inv.invoice_number)


def test_lu_kunde_mit_belgischer_ust_id_warnt_ohne_13b_hinweis(pg_session):
    inv, errors, warnings = _befunde(pg_session, "LU", "BE0123456789")
    try:
        assert CODE not in {e.code for e in errors}
        treffer = [w for w in warnings if w.code == CODE]
        assert len(treffer) == 1
        assert "§ 13b" not in treffer[0].message
        assert "Land und USt-IdNr." in treffer[0].message
    finally:
        cleanup(inv.invoice_number)


@pytest.mark.parametrize("land,ust_id", [
    ("LU", "LU12345678"),
    ("GR", "EL123456789"),
    ("GB", "XI123456789"),
    # 316-1: Monaco fuehrt franzoesische, die Isle of Man britische Nummern.
    ("MC", "FR12345678901"),
    ("IM", "GB123456789"),
    ("lu", " lu 1234 5678 "),
])
def test_passendes_praefix_warnt_nicht(pg_session, land, ust_id):
    inv, errors, warnings = _befunde(pg_session, land, ust_id)
    try:
        assert CODE not in {w.code for w in warnings} | {e.code for e in errors}
    finally:
        cleanup(inv.invoice_number)


def test_ohne_ust_id_keine_praefix_warnung(pg_session):
    inv, _errors, warnings = _befunde(pg_session, "LU", None)
    try:
        assert CODE not in {w.code for w in warnings}
    finally:
        cleanup(inv.invoice_number)


def test_andere_kategorie_warnt_nicht(pg_session):
    inv = _ae_entwurf(pg_session, land="LU", ust_id="DE123456789")
    inv.tax_category = "S"
    pg_session.commit()
    try:
        _, warnings = validate_invoice(inv, _firma(pg_session))
        assert CODE not in {w.code for w in warnings}
    finally:
        cleanup(inv.invoice_number)


def test_spiegelfall_land_de_bleibt_fehler_ohne_zusaetzliche_warnung(pg_session):
    inv, errors, warnings = _befunde(pg_session, "DE", "FR12345678901")
    try:
        assert "AE_DOMESTIC_FOREIGN_VAT_ID" in {e.code for e in errors}
        assert CODE not in {w.code for w in warnings}
    finally:
        cleanup(inv.invoice_number)


def test_finalisieren_geht_durch_und_zeigt_die_warnung_nicht_als_sperre(pg_session):
    inv = _ae_entwurf(pg_session, land="LU", ust_id="DE123456789")
    try:
        r = finalize_with_fake_pipeline(pg_session, inv.id)
        assert r.status_code in (200, 303), html.unescape(r.text)
        pg_session.expire_all()
        assert pg_session.get(Invoice, inv.id).status == "issued"
    finally:
        cleanup(inv.invoice_number)
