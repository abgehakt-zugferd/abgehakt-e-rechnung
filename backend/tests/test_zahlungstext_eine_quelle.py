"""BT-20 und PDF-Zahlungstext aus derselben Quelle (D-6).

Kreuztest: Description in SpecifiedTradePaymentTerms muss dem PDF-Zahlungstext
gleichen, auch wenn payment_terms fehlt (Belegsprache und Belegart).
"""
from __future__ import annotations

import pytest

from app.services.belegsprache.zahlungstext_ausgabe import zahlungstext_fuer_ausgabe
from app.services.zugferd_xml import generate_xml
from tests.factories import company_stub, customer_stub, zugferd_invoice_stub
from tests.test_zugferd_xml import _parse, _text


def _firma(**over):
    return company_stub(bank_iban=None, **over)


def _beleg(**over):
    basis = dict(
        payment_terms=None,
        due_date=None,
        customer=customer_stub(bank_iban=None, bank_bic=None),
    )
    basis.update(over)
    return zugferd_invoice_stub(**basis)


def _bt20(invoice, company):
    root = _parse(generate_xml(invoice, company))
    return _text(root, ".//ram:SpecifiedTradePaymentTerms/ram:Description")


def _pdf_zahlung(invoice, company):
    # Derselbe Aufruf wie pdf_generator/blocks.append_zahlungsblock.
    return zahlungstext_fuer_ausgabe(invoice, company)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"document_language": "de", "invoice_type": None},
        {"document_language": "en", "invoice_type": None},
        {"document_language": "de", "invoice_type": "credit_note"},
        {"document_language": "en", "invoice_type": "credit_note"},
        {"document_language": "de", "invoice_type": "self_billing"},
        {
            "document_language": "de",
            "invoice_type": None,
            "payment_terms": "Netto 14 Tage laut Vereinbarung.",
        },
    ],
    ids=[
        "rechnung_de_ohne",
        "rechnung_en_ohne",
        "storno_de_ohne",
        "storno_en_ohne",
        "gutschrift_ohne",
        "rechnung_mit_bedingungen",
    ],
)
def test_bt20_gleich_pdf_zahlungstext(kwargs):
    inv = _beleg(**kwargs)
    company = _firma()
    pdf = _pdf_zahlung(inv, company)
    assert _bt20(inv, company) == pdf
    assert pdf
