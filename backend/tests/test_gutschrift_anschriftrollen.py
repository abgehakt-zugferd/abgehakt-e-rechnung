"""Gutschrift: Anschriftbefunde folgen Belegrollen (#335).

Naht: validate_invoice (oeffentlicher Weg wie test_anschrift_eine_quelle).
Bei self_billing / self_billing_storno ist der Kunde Leistender (SELLER),
die Firma Empfaenger (BUYER); Felder zeigen auf die jeweilige Stammdatenquelle.
"""
from __future__ import annotations

import pytest

from app.services.validator import validate_invoice
from tests.factories import company_stub, customer_stub, validator_invoice_stub
from tests.probe_daten import STEUER_PROBE_ZEHN

_GUTSCHRIFT_ARTEN = ("self_billing", "self_billing_storno")


def _codes(issues):
    return {i.code for i in issues}


def _kunde(**over):
    kw = dict(
        gutschriftempfaenger=True,
        ust_status="regelbesteuert",
        tax_number=STEUER_PROBE_ZEHN,
    )
    kw.update(over)
    return customer_stub(**kw)


def _gutschrift(art, *, kunde=None, firma=None):
    kw = dict(
        invoice_type=art,
        customer=kunde or _kunde(),
    )
    if art == "self_billing_storno":
        kw["original_invoice_id"] = 1
    return validate_invoice(
        validator_invoice_stub(**kw),
        firma or company_stub(),
    )


def _befund(errors, code):
    treffer = [e for e in errors if e.code == code]
    assert treffer, f"{code} fehlt in {[e.code for e in errors]}"
    return treffer[0]


@pytest.mark.parametrize("art", _GUTSCHRIFT_ARTEN)
def test_gutschrift_kundenname_fehlt_als_seller(art):
    errors, _ = _gutschrift(art, kunde=_kunde(name=""))
    b = _befund(errors, "SELF_BILLING_SELLER_NAME_MISSING")
    assert b.severity == "error"
    assert b.field == "customer.name"
    assert b.message == "Name des Kunden (Leistungserbringer) fehlt."
    assert "BUYER_NAME_MISSING" not in _codes(errors)  # 336-2: kein altes Etikett


@pytest.mark.parametrize("art", _GUTSCHRIFT_ARTEN)
def test_gutschrift_kundenstrasse_fehlt_als_seller(art):
    errors, _ = _gutschrift(art, kunde=_kunde(address_line1=""))
    b = _befund(errors, "SELF_BILLING_SELLER_ADDRESS_MISSING")
    assert b.severity == "error"
    assert b.field == "customer.address"
    assert b.message == (
        "Vollständige Adresse des Kunden (Leistungserbringer) fehlt."
    )
    assert "BUYER_ADDRESS_MISSING" not in _codes(errors)


@pytest.mark.parametrize("art", _GUTSCHRIFT_ARTEN)
def test_gutschrift_firmenname_fehlt_als_buyer(art):
    errors, _ = _gutschrift(art, firma=company_stub(name=""))
    b = _befund(errors, "SELF_BILLING_BUYER_NAME_MISSING")
    assert b.severity == "error"
    assert b.field == "company.name"
    assert b.message == "Firmenname fehlt in den Einstellungen."
    assert "SELLER_NAME_MISSING" not in _codes(errors)


@pytest.mark.parametrize("art", _GUTSCHRIFT_ARTEN)
def test_gutschrift_firmenstrasse_fehlt_als_buyer(art):
    errors, _ = _gutschrift(art, firma=company_stub(address_line1=""))
    b = _befund(errors, "SELF_BILLING_BUYER_ADDRESS_MISSING")
    assert b.severity == "error"
    assert b.field == "company.address"
    assert b.message == (
        "Vollständige Adresse der eigenen Firma (Leistungsempfänger) fehlt."
    )
    assert "SELLER_ADDRESS_MISSING" not in _codes(errors)


def test_normale_rechnung_seller_name_unveraendert():
    errors, _ = validate_invoice(
        validator_invoice_stub(),
        company_stub(name=""),
    )
    b = _befund(errors, "SELLER_NAME_MISSING")
    assert b.field == "company.name"
    assert b.message == "Firmenname fehlt in den Einstellungen."
    assert "SELF_BILLING_SELLER_NAME_MISSING" not in _codes(errors)


def test_normale_rechnung_buyer_address_unveraendert():
    errors, _ = validate_invoice(
        validator_invoice_stub(customer=customer_stub(address_line1="")),
        company_stub(),
    )
    b = _befund(errors, "BUYER_ADDRESS_MISSING")
    assert b.field == "customer.address"
    assert b.message == "Vollständige Adresse des Kunden fehlt."
    assert "SELF_BILLING_BUYER_ADDRESS_MISSING" not in _codes(errors)
