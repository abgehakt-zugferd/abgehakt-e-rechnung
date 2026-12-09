"""Zahlungstext fuer PDF und ZUGFeRD BT-20 aus einer Quelle.

Wenn payment_terms fehlt, entscheidet Belegsprache und Belegart den Fallback
(gleiche Regel wie bisher im PDF). XML und PDF rufen nur diese Funktion.
Nicht zahlungstext_in_belegsprache (Speichern/Finalisieren in zahlungsvorgabe).
"""
from __future__ import annotations

from app.services.auftragszahlung import ohne_ueberweisungsaufforderung
from app.services.belegart import belegart, zahlung_an_kunde
from app.services.belegsprache import darstellung, resolve_belegsprache


def _hat_zahlungsempfaenger(invoice, company) -> bool:
    """Wie pdf_generator.logic.zahlungs_empfaenger, nur als Ja/Nein."""
    if ohne_ueberweisungsaufforderung(invoice):
        return False
    if zahlung_an_kunde(getattr(invoice, "invoice_type", None)):
        kunde = getattr(invoice, "customer", None)
        return bool(kunde and getattr(kunde, "bank_iban", None))
    return bool(company and getattr(company, "bank_iban", None))


def zahlungstext_fuer_ausgabe(invoice, company) -> str:
    """BT-20 / PDF-Zahlungstext; company fuer Empfaengerwahl bei Gutschrift."""
    sprache = resolve_belegsprache(getattr(invoice, "document_language", None) or "de")
    d = darstellung(sprache)
    terms = invoice.payment_terms
    if belegart(invoice.invoice_type).intern == "credit_note" and not terms:
        return d.fallback_storno
    if zahlung_an_kunde(getattr(invoice, "invoice_type", None)):
        if _hat_zahlungsempfaenger(invoice, company):
            return terms or d.fallback_gutschrift_ueberweisung
        return terms or d.fallback_gutschrift_ohne
    return terms or d.fallback_zahlbar
