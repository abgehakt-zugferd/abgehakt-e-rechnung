"""Gemeinsame Formularlogik fuer Firmeneinstellungen (POST /settings/firma).

Ersteinrichtung (setup) speichert die USt-IdNr. heute ungeprueft (D-5); spaeter
soll sie `eingaben_pruefen` unveraendert aufrufen koennen.
"""
from __future__ import annotations

from decimal import Decimal

from app.darstellung import betrag
from app.laender import land_pruefen, normalisiere_land
from app.models.company import Company
from app.services import ust_id_maske
from app.services.adresse import bereinige_adresszeile2
from app.services.bankverbindung import normalisiere_bic, normalisiere_iban, pruefe_bic, pruefe_iban
from app.services.formularfehler import erstes_fehlerfeld as _erstes_fehlerfeld
from app.services.formularfehler import fehler_ordnen
from app.services.invoice_number import pruefe_praefix
from app.services.pflichtangaben import RECHTSFORMEN
from app.services.steuer_ruecklage import (
    gewerbe_hebesatz as ruecklage_hebesatz,
    kst_satz_percent as ruecklage_kst,
    pruefe_eingaben as pruefe_steuer_ruecklage,
    soli_auf_kst_percent as ruecklage_soli,
)

# Dokumentreihenfolge der pruefbaren Felder (Autofocus + Zusammenfassung).
FELD_REIHENFOLGE = (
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
        invoice_prefix=company.invoice_prefix or "RE",
        invoice_year_in_number=company.invoice_year_in_number,
        payment_terms_default=company.payment_terms_default or "",
        payment_terms_default_en=company.payment_terms_default_en or "",
        kst_satz_percent=betrag(ruecklage_kst(company), 1),
        soli_auf_kst_percent=betrag(ruecklage_soli(company), 1),
        gewerbe_hebesatz=str(ruecklage_hebesatz(company)),
    )


def _steuer_feldfehler(
    kst: str, soli: str, hebesatz: str,
) -> dict[str, str]:
    meldung = pruefe_steuer_ruecklage(kst, soli, hebesatz)
    if not meldung:
        return {}
    if "Gewerbehebesatz" in meldung:
        return {"gewerbe_hebesatz": meldung}
    if "Solidaritätszuschlag" in meldung:
        return {"soli_auf_kst_percent": meldung}
    return {"kst_satz_percent": meldung}


def werte_aus_post(form) -> dict:
    """Liest die Firmenfelder aus einem Starlette-Formdict (settings und spaeter setup)."""
    def f(name: str, default: str = "") -> str:
        return str(form.get(name, default) or default)

    return formularwerte(
        name=f("name"), address_line1=f("address_line1"),
        address_line2=f("address_line2"), zip_code=f("zip_code"),
        city=f("city"), country=f("country"), tax_number=f("tax_number"),
        vat_id=f("vat_id"), email=f("email"), phone=f("phone"),
        contact_name=f("contact_name"), bank_iban=f("bank_iban"),
        bank_bic=f("bank_bic"), bank_name=f("bank_name"),
        rechtsform=f("rechtsform"), sitz=f("sitz"),
        registergericht=f("registergericht"), registernummer=f("registernummer"),
        vertretung=f("vertretung"), aufsichtsrat_vorsitz=f("aufsichtsrat_vorsitz"),
        invoice_prefix=f("invoice_prefix", "RE"),
        # Fehlt das Feld (Checkbox aus ODER Test ohne Feld): bisheriges Form("on").
        invoice_year_in_number=str(
            form["invoice_year_in_number"]
            if "invoice_year_in_number" in form else "on"
        ),
        payment_terms_default=f("payment_terms_default"),
        payment_terms_default_en=f("payment_terms_default_en"),
        kst_satz_percent=f("kst_satz_percent", "15"),
        soli_auf_kst_percent=f("soli_auf_kst_percent", "5.5"),
        gewerbe_hebesatz=f("gewerbe_hebesatz", "400"),
    )


def eingaben_pruefen(*, werte: dict, eintrag: Company) -> dict[str, str]:
    """Sammelt alle Feldfehler; leeres dict heisst speicherbereit.

    setup kann dieselbe Funktion spaeter unveraendert aufrufen.
    """
    fehler: dict[str, str] = {}
    if (meldung := pruefe_praefix(werte["invoice_prefix"])):
        fehler["invoice_prefix"] = meldung
    if (meldung := land_pruefen(werte["country"])):
        fehler["country"] = meldung
    if werte["rechtsform"] not in RECHTSFORMEN:
        fehler["rechtsform"] = RECHTSFORM_PFLICHT
    fehler.update(_steuer_feldfehler(
        werte["kst_satz_percent"], werte["soli_auf_kst_percent"],
        werte["gewerbe_hebesatz"],
    ))
    if (meldung := pruefe_iban(werte["bank_iban"])):
        fehler["bank_iban"] = meldung
    if (meldung := pruefe_bic(werte["bank_bic"])):
        fehler["bank_bic"] = meldung
    if not werte["payment_terms_default"].strip():
        fehler["payment_terms_default"] = ZAHLUNG_PFLICHT
    if not werte["payment_terms_default_en"].strip():
        fehler["payment_terms_default_en"] = ZAHLUNG_PFLICHT
    if (meldung := ust_id_maske.pruefen(eintrag, werte["vat_id"])):
        fehler["vat_id"] = meldung
    return fehler_ordnen(fehler, FELD_REIHENFOLGE)


def speichern(company: Company, werte: dict) -> str | None:
    """Schreibt alle Felder. Vorher muss eingaben_pruefen leer gewesen sein.

    Rueckgabe: USt-Meldung von uebernehmen (sollte None sein) oder None.
    """
    # ZUERST pruefen, dann erst etwas setzen (siehe Kommentar in settings.save_company
    # zum Praefix / GoBD-Archiv). uebernehmen ist nebenwirkungsfrei bei Fehler.
    if (meldung := ust_id_maske.uebernehmen(company, werte["vat_id"])):
        return meldung
    company.name = werte["name"].strip()
    company.address_line1 = werte["address_line1"].strip()
    company.address_line2 = bereinige_adresszeile2(
        werte["name"], werte["address_line2"],
    )
    company.zip_code = werte["zip_code"].strip()
    company.city = werte["city"].strip()
    company.country = normalisiere_land(werte["country"])
    company.tax_number = werte["tax_number"].strip() or None
    company.email = werte["email"].strip() or None
    company.phone = werte["phone"].strip() or None
    company.contact_name = werte["contact_name"].strip() or None
    company.bank_iban = normalisiere_iban(werte["bank_iban"])
    company.bank_bic = normalisiere_bic(werte["bank_bic"])
    company.bank_name = werte["bank_name"].strip() or None
    company.rechtsform = werte["rechtsform"]
    company.sitz = werte["sitz"].strip() or None
    company.registergericht = werte["registergericht"].strip() or None
    company.registernummer = werte["registernummer"].strip() or None
    company.vertretung = werte["vertretung"].strip() or None
    company.aufsichtsrat_vorsitz = werte["aufsichtsrat_vorsitz"].strip() or None
    company.invoice_prefix = werte["invoice_prefix"].strip() or "RE"
    company.invoice_year_in_number = bool(werte["invoice_year_in_number"])
    company.payment_terms_default = werte["payment_terms_default"].strip()
    company.payment_terms_default_en = werte["payment_terms_default_en"].strip()
    company.kst_satz_percent = Decimal(
        werte["kst_satz_percent"].replace(",", ".").strip(),
    )
    company.soli_auf_kst_percent = Decimal(
        werte["soli_auf_kst_percent"].replace(",", ".").strip(),
    )
    company.gewerbe_hebesatz = int(werte["gewerbe_hebesatz"].strip())
    return None
