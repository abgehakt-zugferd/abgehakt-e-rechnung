"""Anschriftbefunde fuer Leistenden und Empfaenger.

Eine Stelle fuer Name und Strasse/PLZ/Ort; Codes und Felder richten sich nach
Belegrolle und Stammdatenquelle (Firma oder Kunde). Urteil nur ueber
adresse.anschrift_luecken.
"""
from app.services.adresse import anschrift_luecken
from app.services.belegrollen import besetzung
from app.services.pruefregeln.befund import Issue
from app.services.pruefregeln.kontext import Pruefkontext


def verkaeufer_befunde(kontext: Pruefkontext) -> list[Issue]:
    """Name und Anschrift des Leistenden (bei Gutschrift: der Kunde)."""
    verkaeufer, _, verkaeufer_ist_firma = _parteien(kontext, kontext.invoice.customer)
    return anschrift_befunde(verkaeufer, rolle="seller", ist_firma=verkaeufer_ist_firma)


def erwerber_befunde(kontext: Pruefkontext, kunde) -> list[Issue]:
    """Name und Anschrift des Empfaengers (bei Gutschrift: die eigene Firma)."""
    _, erwerber, verkaeufer_ist_firma = _parteien(kontext, kunde)
    return anschrift_befunde(erwerber, rolle="buyer", ist_firma=not verkaeufer_ist_firma)


def _parteien(kontext: Pruefkontext, kunde):
    # Unbekannter Typ: kein Rollentausch (besetzung wuerde werfen). Firma bleibt
    # Leistender, Kunde Empfaenger; INVOICE_TYPE_INVALID kommt aus belegbezug.
    if kontext.belegart is None:
        return kontext.company, kunde, True
    rollen = besetzung(kontext.invoice, kontext.company, kunde)
    return rollen.verkaeufer, rollen.erwerber, rollen.verkaeufer_ist_firma


def anschrift_befunde(partei, *, rolle: str, ist_firma: bool) -> list[Issue]:
    """rolle: 'seller' (Leistender) oder 'buyer' (Empfaenger).

    partei: Partei aus besetzung, oder Firma/Kunde (getattr wie anschrift_luecken).
    """
    luecken = anschrift_luecken(partei)
    feld = "company" if ist_firma else "customer"
    name_code, name_msg, addr_code, addr_msg = _texte(rolle, ist_firma)
    befunde: list[Issue] = []
    if "name" in luecken:
        befunde.append(Issue(
            name_code, "error", name_msg, f"{feld}.name",
        ))
    if luecken.keys() - {"name"}:  # Strasse, PLZ oder Ort
        befunde.append(Issue(
            addr_code, "error", addr_msg, f"{feld}.address",
        ))
    return befunde


def _texte(rolle: str, ist_firma: bool) -> tuple[str, str, str, str]:
    if rolle == "seller":
        if ist_firma:
            return (
                "SELLER_NAME_MISSING",
                "Firmenname fehlt in den Einstellungen.",
                "SELLER_ADDRESS_MISSING",
                "Vollständige Adresse des Leistungserbringers fehlt.",
            )
        return (
            "SELF_BILLING_SELLER_NAME_MISSING",
            "Name des Kunden (Leistungserbringer) fehlt.",
            "SELF_BILLING_SELLER_ADDRESS_MISSING",
            "Vollständige Adresse des Kunden (Leistungserbringer) fehlt.",
        )
    if ist_firma:
        return (
            "SELF_BILLING_BUYER_NAME_MISSING",
            "Firmenname fehlt in den Einstellungen.",
            "SELF_BILLING_BUYER_ADDRESS_MISSING",
            "Vollständige Adresse der eigenen Firma (Leistungsempfänger) fehlt.",
        )
    return (
        "BUYER_NAME_MISSING",
        "Name des Kunden fehlt.",
        "BUYER_ADDRESS_MISSING",
        "Vollständige Adresse des Kunden fehlt.",
    )
