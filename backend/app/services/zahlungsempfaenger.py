"""Wer bei einem Beleg das Geld bekommt: Firma oder (bei Gutschrift) Kunde.

Eine Stelle fuer PDF-Bankblock, PDF-Fuss, EPC-QR, ZUGFeRD-PaymentMeans und den
Zahlungstext-Fallback (belegsprache/zahlungstext_ausgabe.py), damit PDF und XML
gleich urteilen (D-6, #340).
"""
from __future__ import annotations

from typing import Literal, NamedTuple

from app.services.auftragszahlung import ohne_ueberweisungsaufforderung
from app.services.belegart import zahlung_an_kunde


class ZahlungsEmpfaenger(NamedTuple):
    name: str
    iban: str
    bic: str | None
    bank_name: str | None
    wer: Literal["Kunde", "Firma"]


def zahlungs_empfaenger(invoice, company) -> ZahlungsEmpfaenger | None:
    """Empfaenger fuer Anzeige, EPC-QR und PaymentMeans, oder None."""
    if ohne_ueberweisungsaufforderung(invoice):
        return None
    customer = getattr(invoice, "customer", None)
    if zahlung_an_kunde(getattr(invoice, "invoice_type", None)):
        if not customer or not customer.bank_iban:
            return None
        return ZahlungsEmpfaenger(
            customer.name, customer.bank_iban, customer.bank_bic,
            customer.bank_name, "Kunde",
        )
    if company.bank_iban:
        return ZahlungsEmpfaenger(
            company.name, company.bank_iban, company.bank_bic,
            company.bank_name, "Firma",
        )
    return None
