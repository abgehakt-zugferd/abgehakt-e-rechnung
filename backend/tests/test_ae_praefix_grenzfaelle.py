"""Grenzfaelle zur AE-Praefix-Warnung (#314): Land GB/GR und VIES-Aufteilung.

Sicherstellt, dass die Warnungs-Zuordnung (Land → zulaessige Praefixe) die
VIES-Abbildung nicht mitzieht: eine britische Nummer bleibt GB, und Land GB
mit Praefix GB bzw. Land GR mit Praefix GR loesen keine Warnung aus.
"""
from app.services.ust_id_pruefung import aufteilen_ust_id
from app.services.validator import validate_invoice
from tests.helpers.finalize_pipeline import cleanup
from tests.test_finalisieren_ae_inland_sperre import _ae_entwurf, _firma

CODE = "AE_VAT_ID_COUNTRY_MISMATCH"


def test_land_gb_mit_gb_praefix_warnt_nicht(pg_session):
    inv = _ae_entwurf(pg_session, land="GB", ust_id="GB" + "123456789")
    try:
        _errors, warnings = validate_invoice(inv, _firma(pg_session))
        assert CODE not in {w.code for w in warnings}
    finally:
        cleanup(inv.invoice_number)


def test_land_gr_mit_gr_praefix_warnt_nicht(pg_session):
    inv = _ae_entwurf(pg_session, land="GR", ust_id="GR" + "123456789")
    try:
        _errors, warnings = validate_invoice(inv, _firma(pg_session))
        assert CODE not in {w.code for w in warnings}
    finally:
        cleanup(inv.invoice_number)


def test_aufteilen_laesst_gb_praefix_unveraendert():
    assert aufteilen_ust_id("GB" + "123456789") == ("GB", "123456789")
