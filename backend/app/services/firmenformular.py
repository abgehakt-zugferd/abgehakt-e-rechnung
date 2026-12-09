"""Gemeinsame Formularlogik fuer Firmeneinstellungen und Ersteinrichtung.

Stammdaten (Anschrift, Land, Rechtsform, Bank, USt-IdNr., Register) prueft und
schreibt `stammdaten_pruefen` / `stammdaten_uebernehmen`. Die Firmenmaske ergaenzt
nur maskeneigene Felder; POST /setup ruft dieselben Bausteine.
"""
from __future__ import annotations

from app.darstellung import betrag
from app.laender import land_pruefen
from app.models.company import Company
from app.services import ust_id_maske
from app.services.adresse import anschrift_pruefen, anschrift_uebernehmen
from app.services.bankverbindung import bank_feldfehler, bank_uebernehmen
from app.services.formularfehler import erstes_fehlerfeld as _erstes_fehlerfeld
from app.services.formularfehler import fehler_ordnen
from app.services.invoice_number import DEFAULT_INVOICE_PREFIX, pruefe_praefix
from app.services.pflichtangaben import RECHTSFORMEN
from app.services.steuer_ruecklage import (
    eingaben_lesen as steuer_eingaben_lesen,
    gewerbe_hebesatz as ruecklage_hebesatz,
    kst_satz_percent as ruecklage_kst,
    soli_auf_kst_percent as ruecklage_soli,
)

# Dokumentreihenfolge der pruefbaren Felder (Autofocus + Zusammenfassung).
FELD_REIHENFOLGE = (
    "name", "address_line1", "zip_code", "city",
    "country", "rechtsform", "vat_id",
    "kst_satz_percent", "soli_auf_kst_percent", "gewerbe_hebesatz",
    "bank_iban", "bank_bic", "invoice_prefix",
    "payment_terms_default", "payment_terms_default_en",
)

ZAHLUNG_PFLICHT = (
    "Deutsche und englische Standard-Zahlungsbedingungen sind Pflichtfelder."
)
RECHTSFORM_PFLICHT = "Bitte die Rechtsform wählen (Pflichtangaben auf Rechnungen)."


def erstes_fehlerfeld(fehler: dict[str, str]) -> str | None:
    return _erstes_fehlerfeld(fehler, FELD_REIHENFOLGE)


def formularwerte(
    *,
    name, address_line1, address_line2, zip_code, city, country,
    tax_number, vat_id, email, phone, contact_name,
    bank_iban, bank_bic, bank_name,
    rechtsform, sitz, registergericht, registernummer, vertretung,
    aufsichtsrat_vorsitz, invoice_prefix, invoice_year_in_number,
    payment_terms_default, payment_terms_default_en,
    kst_satz_percent, soli_auf_kst_percent, gewerbe_hebesatz,
) -> dict:
    jahr = invoice_year_in_number in ("on", "1", True)
    return dict(
        name=name, address_line1=address_line1, address_line2=address_line2,
        zip_code=zip_code, city=city, country=country,
        tax_number=tax_number, vat_id=vat_id, email=email, phone=phone,
        contact_name=contact_name, bank_iban=bank_iban, bank_bic=bank_bic,
        bank_name=bank_name, rechtsform=rechtsform, sitz=sitz,
        registergericht=registergericht, registernummer=registernummer,
        vertretung=vertretung, aufsichtsrat_vorsitz=aufsichtsrat_vorsitz,
        invoice_prefix=invoice_prefix,
        invoice_year_in_number="on" if jahr else "",
        payment_terms_default=payment_terms_default,
        payment_terms_default_en=payment_terms_default_en,
        kst_satz_percent=kst_satz_percent,
        soli_auf_kst_percent=soli_auf_kst_percent,
        gewerbe_hebesatz=gewerbe_hebesatz,
    )


def werte_aus_firma(company: Company) -> dict:
    """Feldwerte fuer GET Einstellungen aus der gespeicherten Firma."""
    return formularwerte(
        name=company.name or "",
        address_line1=company.address_line1 or "",
        address_line2=company.address_line2 or "",
        zip_code=company.zip_code or "",
        city=company.city or "",
        country=company.country or "",
        tax_number=company.tax_number or "",
        vat_id=company.vat_id or "",
        email=company.email or "",
        phone=company.phone or "",
        contact_name=company.contact_name or "",
        bank_iban=company.bank_iban or "",
        bank_bic=company.bank_bic or "",
        bank_name=company.bank_name or "",
        rechtsform=company.rechtsform or "",
        sitz=company.sitz or "",
        registergericht=company.registergericht or "",
        registernummer=company.registernummer or "",
        vertretung=company.vertretung or "",
        aufsichtsrat_vorsitz=company.aufsichtsrat_vorsitz or "",
        invoice_prefix=company.invoice_prefix or DEFAULT_INVOICE_PREFIX,
        invoice_year_in_number=company.invoice_year_in_number,
        payment_terms_default=company.payment_terms_default or "",
        payment_terms_default_en=company.payment_terms_default_en or "",
        kst_satz_percent=betrag(ruecklage_kst(company), 1),
        soli_auf_kst_percent=betrag(ruecklage_soli(company), 1),
        gewerbe_hebesatz=str(ruecklage_hebesatz(company)),
    )


def stammdaten_pruefen(*, werte: dict, eintrag: Company) -> dict[str, str]:
    """Anschrift, Land, Rechtsform, Bank, USt-IdNr.; Einrichtung und Maske."""
    fehler: dict[str, str] = {}
    fehler.update(anschrift_pruefen(werte))
    if (meldung := land_pruefen(werte["country"])):
        fehler["country"] = meldung
    if werte.get("rechtsform") not in RECHTSFORMEN:
        fehler["rechtsform"] = RECHTSFORM_PFLICHT
    fehler.update(bank_feldfehler(werte.get("bank_iban"), werte.get("bank_bic")))
    if (meldung := ust_id_maske.pruefen(eintrag, werte.get("vat_id"))):
        fehler["vat_id"] = meldung
    return fehler


def stammdaten_uebernehmen(company: Company, werte: dict) -> str | None:
    """Schreibt Stammdaten. USt zuerst (nebenwirkungsfrei bei Fehler)."""
    # ZUERST pruefen, dann erst etwas setzen (siehe Kommentar in settings.save_company
    # zum Praefix / GoBD-Archiv). uebernehmen ist nebenwirkungsfrei bei Fehler.
    if (meldung := ust_id_maske.uebernehmen(company, werte["vat_id"])):
        return meldung
    anschrift_uebernehmen(company, werte)
    company.tax_number = werte["tax_number"].strip() or None
    bank_uebernehmen(company, werte)
    company.rechtsform = werte["rechtsform"]
    company.sitz = werte["sitz"].strip() or None
    company.registergericht = werte["registergericht"].strip() or None
    company.registernummer = werte["registernummer"].strip() or None
    company.vertretung = werte["vertretung"].strip() or None
    company.aufsichtsrat_vorsitz = werte["aufsichtsrat_vorsitz"].strip() or None
    return None


def eingaben_pruefen(*, werte: dict, eintrag: Company) -> dict[str, str]:
    """Sammelt alle Feldfehler; leeres dict heisst speicherbereit."""
    fehler = stammdaten_pruefen(werte=werte, eintrag=eintrag)
    if (meldung := pruefe_praefix(werte["invoice_prefix"])):
        fehler["invoice_prefix"] = meldung
    _, steuer_fehler = steuer_eingaben_lesen(
        werte["kst_satz_percent"], werte["soli_auf_kst_percent"],
        werte["gewerbe_hebesatz"],
    )
    fehler.update(steuer_fehler)
    if not werte["payment_terms_default"].strip():
        fehler["payment_terms_default"] = ZAHLUNG_PFLICHT
    if not werte["payment_terms_default_en"].strip():
        fehler["payment_terms_default_en"] = ZAHLUNG_PFLICHT
    return fehler_ordnen(fehler, FELD_REIHENFOLGE)


def speichern(company: Company, werte: dict) -> str | None:
    """Schreibt alle Felder. Vorher muss eingaben_pruefen leer gewesen sein.

    Rueckgabe: USt-Meldung von uebernehmen (sollte None sein) oder None.
    """
    if (meldung := stammdaten_uebernehmen(company, werte)):
        return meldung
    company.contact_name = werte["contact_name"].strip() or None
    company.invoice_prefix = (
        werte["invoice_prefix"].strip() or DEFAULT_INVOICE_PREFIX
    )
    company.invoice_year_in_number = bool(werte["invoice_year_in_number"])
    company.payment_terms_default = werte["payment_terms_default"].strip()
    company.payment_terms_default_en = werte["payment_terms_default_en"].strip()
    steuer, _ = steuer_eingaben_lesen(
        werte["kst_satz_percent"], werte["soli_auf_kst_percent"],
        werte["gewerbe_hebesatz"],
    )
    company.kst_satz_percent = steuer["kst_satz_percent"]
    company.soli_auf_kst_percent = steuer["soli_auf_kst_percent"]
    company.gewerbe_hebesatz = steuer["gewerbe_hebesatz"]
    return None
