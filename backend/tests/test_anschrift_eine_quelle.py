"""Kreuztest: Anschrift-Luecke hat eine Quelle (332-2).

Naht: anschrift_pruefen, einrichtung_luecke und validate_invoice (oeffentlicher
Weg der Pruefregeln) beurteilen Leerzeichen je Pflichtfeld gleich.
"""
from __future__ import annotations

import pytest

from app.services.adresse import ANSCHRIFT_PFLICHTFELDER, anschrift_pruefen
from app.services.ersteinrichtung import einrichtung_luecke
from app.services.validator import validate_invoice
from tests.factories import (
    company_stub,
    customer_stub,
    validator_invoice_stub,
)

LEER = "   "

_CODE = {
    "name": ("SELLER_NAME_MISSING", "BUYER_NAME_MISSING"),
    "address_line1": ("SELLER_ADDRESS_MISSING", "BUYER_ADDRESS_MISSING"),
    "zip_code": ("SELLER_ADDRESS_MISSING", "BUYER_ADDRESS_MISSING"),
    "city": ("SELLER_ADDRESS_MISSING", "BUYER_ADDRESS_MISSING"),
}


def _basis() -> dict[str, str]:
    return {
        "name": "Probe Anschrift Quelle",
        "address_line1": "Probeweg 1",
        "zip_code": "80331",
        "city": "Muenchen",
    }


def _codes(issues) -> set[str]:
    return {i.code for i in issues}


@pytest.mark.parametrize("feld", ANSCHRIFT_PFLICHTFELDER)
def test_anschrift_pruefen_leerraum(feld):
    werte = _basis()
    werte[feld] = LEER
    assert feld in anschrift_pruefen(werte)


@pytest.mark.parametrize("feld", ANSCHRIFT_PFLICHTFELDER)
def test_einrichtung_luecke_leerraum(feld):
    firma = company_stub(**{feld: LEER})
    assert einrichtung_luecke(firma) is not None


@pytest.mark.parametrize("feld", ANSCHRIFT_PFLICHTFELDER)
def test_pruefregel_aussteller_leerraum(feld):
    seller_code, _ = _CODE[feld]
    errors, _ = validate_invoice(
        validator_invoice_stub(),
        company_stub(**{feld: LEER}),
    )
    assert seller_code in _codes(errors)


@pytest.mark.parametrize("feld", ANSCHRIFT_PFLICHTFELDER)
def test_pruefregel_empfaenger_leerraum(feld):
    _, buyer_code = _CODE[feld]
    errors, _ = validate_invoice(
        validator_invoice_stub(customer=customer_stub(**{feld: LEER})),
        company_stub(),
    )
    assert buyer_code in _codes(errors)
