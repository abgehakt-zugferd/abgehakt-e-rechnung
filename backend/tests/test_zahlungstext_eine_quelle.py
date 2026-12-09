"""BT-20 und PDF-Zahlungstext aus derselben Quelle (D-6).

Kreuztest: Description in SpecifiedTradePaymentTerms muss dem PDF-Zahlungstext
gleichen, auch wenn payment_terms fehlt (Belegsprache und Belegart).
"""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest

from reportlab.lib.enums import TA_RIGHT
from reportlab.platypus import Paragraph

from app.services.belegsprache import belegdarstellung
from app.services.pdf_generator.blocks import append_zahlungsblock, create_styles
from app.services.zugferd_xml import generate_xml
from tests.factories import company_stub, customer_stub, zugferd_invoice_stub
from tests.probe_daten import IBAN_PROBE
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


def _absaetze(flowables):
    """Alle Paragraph-Texte, auch in KeepTogether und Tabellenzellen."""
    for f in flowables:
        if isinstance(f, Paragraph):
            yield f.text
        elif isinstance(f, (list, tuple)):
            yield from _absaetze(f)
        else:
            yield from _absaetze(getattr(f, "_content", None) or [])
            for zeile in getattr(f, "_cellvalues", None) or []:
                yield from _absaetze(zeile)


def _pdf_zahlung(invoice, company):
    """Der Zahlungstext, wie ihn die PDF-Route wirklich setzt (337-2)."""
    story = []
    styles = create_styles("Helvetica", "Helvetica-Bold", TA_RIGHT)
    append_zahlungsblock(
        story, invoice, company, belegdarstellung(invoice), styles, "Helvetica",
    )
    return list(_absaetze(story))


_KUNDE_MIT_IBAN = dict(customer=customer_stub(bank_iban=IBAN_PROBE, bank_bic=None))

_FAELLE = {
    "rechnung_de_ohne": ({"document_language": "de"}, "Zahlbar ohne Abzug."),
    "rechnung_en_ohne": ({"document_language": "en"}, "Payable without deduction."),
    "storno_de_ohne": (
        {"document_language": "de", "invoice_type": "credit_note"},
        "Stornorechnung zur ursprünglichen Rechnung.",
    ),
    "storno_en_ohne": (
        {"document_language": "en", "invoice_type": "credit_note"},
        "Cancellation of the original invoice.",
    ),
    "gutschrift_ohne_iban": (
        {"document_language": "de", "invoice_type": "self_billing"},
        "Gutschrift ohne Zahlungsaufforderung.",
    ),
    "gutschrift_mit_kunden_iban": (
        {"document_language": "de", "invoice_type": "self_billing", **_KUNDE_MIT_IBAN},
        "Bitte überweisen Sie den Gutschriftbetrag auf die unten genannte Bankverbindung.",
    ),
    "gutschrift_storno_ohne": (
        {"document_language": "de", "invoice_type": "self_billing_storno",
         "original_invoice_id": 1,
         "original_invoice": SimpleNamespace(
             invoice_number="HG-PROBE-1", issue_date=date(2026, 1, 15))},
        "Zahlbar ohne Abzug.",
    ),
    "rechnung_mit_bedingungen": (
        {"document_language": "de", "payment_terms": "Netto 14 Tage laut Vereinbarung."},
        "Netto 14 Tage laut Vereinbarung.",
    ),
}


@pytest.mark.parametrize("fall", list(_FAELLE))
def test_bt20_gleich_pdf_zahlungstext(fall):
    kwargs, erwartet = _FAELLE[fall]
    inv = _beleg(**{"invoice_type": None, **kwargs})
    company = _firma()
    assert _bt20(inv, company) == erwartet
    assert erwartet in _pdf_zahlung(inv, company)
