"""Wer bei einem Beleg das Geld bekommt: Firma oder (bei Gutschrift) Kunde.

Eine Stelle fuer PDF-Bankblock, EPC-QR und den Zahlungstext-Fallback
(belegsprache/zahlungstext_ausgabe.py), damit PDF und XML gleich urteilen (D-6).
"""
from __future__ import annotations

from app.services.auftragszahlung import ohne_ueberweisungsaufforderung
from app.services.belegart import zahlung_an_kunde


def zahlungs_empfaenger(invoice, company):
    """(Name, IBAN, BIC, Bankname) für Anzeige und EPC-QR, oder None."""
    if ohne_ueberweisungsaufforderung(invoice):
        return None
    customer = getattr(invoice, "customer", None)
    if zahlung_an_kunde(getattr(invoice, "invoice_type", None)):
        if not customer or not customer.bank_iban:
            return None
        return (customer.name, customer.bank_iban, customer.bank_bic, customer.bank_name)
    if company.bank_iban:
        return (company.name, company.bank_iban, company.bank_bic, company.bank_name)
    return None
