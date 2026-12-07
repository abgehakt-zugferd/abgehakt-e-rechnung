"""Gemeinsame Formularlogik fuer Anlegen und Bearbeiten eines Kunden."""

from __future__ import annotations

from app.laender import land_pruefen as _land_pruefen, normalisiere_land
from app.models.customer import Customer
from app.services import empfaenger
from app.services import ust_id_maske
from app.services.adresse import bereinige_adresszeile2
from app.services.bankverbindung import normalisiere_bic, normalisiere_iban, pruefe_bic, pruefe_iban
from app.services.steuerstatus import (
    UST_STATUS_UNGEKLAERT,
    steuerfelder_uebernehmen,
    ust_status_aus_formular,
)

# Wertevorraete der Kundenvorgaben (Festlegung 13): Formular und DB-CHECK
# (Migration 025) pruefen denselben Vorrat. Ausserhalb des Vorrats ist ein
# manipulierter POST, kein Tippfehler — die Auswahl bietet nur diese Werte.
AUFTRAG_STEUER_WERTE = frozenset({"AE"})
BELEGSPRACHE_VORGABEN = frozenset({"de", "en"})

# Dokumentreihenfolge der pruefbaren Felder (Autofocus + Zusammenfassung).
FELD_REIHENFOLGE = (
    "customer_number", "country", "vat_id", "cc_emails",
    "bank_iban", "bank_bic", "auftrag_steuer", "belegsprache_vorgabe",
)


def vorgaben_pruefen(auftrag_steuer: str, belegsprache_vorgabe: str) -> dict[str, str]:
    """Prueft beide Vorgaben; leeres dict heisst in Ordnung.

    Der DB-CHECK allein wuerde aus einem manipulierten POST einen 500er machen;
    hier wird derselbe Vorrat vorher als Formularfehler gemeldet.
    """
    fehler: dict[str, str] = {}
    steuer = (auftrag_steuer or "").strip()
    if steuer and steuer not in AUFTRAG_STEUER_WERTE:
        fehler["auftrag_steuer"] = f"Unbekannte Steuervorgabe: {steuer}"
    sprache = (belegsprache_vorgabe or "").strip()
    if sprache and sprache not in BELEGSPRACHE_VORGABEN:
        fehler["belegsprache_vorgabe"] = f"Unbekannte Belegsprachenvorgabe: {sprache}"
    return fehler


def vorgaben_speichern(
    customer: Customer,
    *,
    auftrag_steuer: str,
    kopftext: str,
    fusstext: str,
    zahlungshinweis: str,
    belegsprache_vorgabe: str,
) -> None:
    customer.auftrag_steuer = (auftrag_steuer or "").strip() or None
    customer.kopftext = kopftext.strip() or None
    customer.fusstext = fusstext.strip() or None
    customer.zahlungshinweis = zahlungshinweis.strip() or None
    customer.belegsprache_vorgabe = (belegsprache_vorgabe or "").strip() or None


def bank_felder(bank_iban: str, bank_bic: str, bank_name: str) -> tuple[dict, dict[str, str]]:
    """Normalisiert Bankfelder oder liefert Rohwerte + Feldfehler."""
    roh = {
        "bank_iban": bank_iban,
        "bank_bic": bank_bic,
        "bank_name": bank_name,
    }
    fehler: dict[str, str] = {}
    iban_fehler = pruefe_iban(bank_iban)
    if iban_fehler:
        fehler["bank_iban"] = iban_fehler
    bic_fehler = pruefe_bic(bank_bic)
    if bic_fehler:
        fehler["bank_bic"] = bic_fehler
    if fehler:
        return roh, fehler
    return {
        "bank_iban": bank_iban,
        "bank_bic": bank_bic,
        "bank_name": bank_name.strip(),
    }, {}


def bank_speichern(customer: Customer, felder: dict) -> None:
    customer.bank_iban = normalisiere_iban(felder.get("bank_iban"))
    customer.bank_bic = normalisiere_bic(felder.get("bank_bic"))
    customer.bank_name = (felder.get("bank_name") or "").strip() or None


def stammdaten_setzen(
    customer: Customer,
    *,
    name: str,
    address_line1: str,
    address_line2: str,
    zip_code: str,
    city: str,
    country: str,
    email: str,
    cc_emails: str,
    phone: str,
    notes: str,
    is_active: str,
) -> None:
    customer.name = name.strip()
    customer.address_line1 = address_line1.strip()
    customer.address_line2 = bereinige_adresszeile2(name, address_line2)
    customer.zip_code = zip_code.strip()
    customer.city = city.strip()
    customer.country = normalisiere_land(country)
    customer.email = email.strip() or None
    customer.cc_emails = empfaenger.normalisiere(cc_emails) or None
    customer.phone = phone.strip() or None
    customer.notes = notes.strip() or None
    customer.is_active = (is_active == "1")


def steuer_speichern(
    customer: Customer,
    *,
    ust_status: str,
    gutschriftempfaenger: str,
    tax_number: str,
) -> None:
    steuerfelder_uebernehmen(
        customer,
        ust_status_roh=ust_status,
        gutschriftempfaenger_roh=gutschriftempfaenger,
        tax_number_roh=tax_number,
    )


def stamm_und_steuer_speichern(
    customer: Customer,
    *,
    name, address_line1, address_line2, zip_code, city, country,
    email, cc_emails, phone, notes, is_active,
    ust_status, gutschriftempfaenger, tax_number,
) -> None:
    stammdaten_setzen(
        customer, name=name, address_line1=address_line1,
        address_line2=address_line2, zip_code=zip_code, city=city,
        country=country, email=email, cc_emails=cc_emails, phone=phone,
        notes=notes, is_active=is_active,
    )
    steuer_speichern(
        customer, ust_status=ust_status,
        gutschriftempfaenger=gutschriftempfaenger, tax_number=tax_number,
    )


def formularwerte(
    *, number, name, address_line1, address_line2, zip_code, city, country,
    vat_id, tax_number, ust_status, gutschriftempfaenger, email, phone, notes,
    cc_emails, auftrag_steuer="", kopftext="", fusstext="", zahlungshinweis="",
    belegsprache_vorgabe="", is_active="1", bank_iban="", bank_bic="",
    bank_name="",
) -> dict:
    status = ust_status_aus_formular(ust_status) or UST_STATUS_UNGEKLAERT
    aktiv = is_active if is_active in ("0", "1") else "1"
    return dict(
        customer_number=number, name=name, address_line1=address_line1,
        address_line2=address_line2, zip_code=zip_code, city=city,
        country=country, vat_id=vat_id, tax_number=tax_number,
        ust_status=status, gutschriftempfaenger=gutschriftempfaenger,
        email=email, phone=phone, notes=notes, cc_emails=cc_emails,
        auftrag_steuer=auftrag_steuer, kopftext=kopftext, fusstext=fusstext,
        zahlungshinweis=zahlungshinweis, belegsprache_vorgabe=belegsprache_vorgabe,
        is_active=aktiv, bank_iban=bank_iban, bank_bic=bank_bic,
        bank_name=bank_name,
    )


def werte_aus_kunde(customer: Customer) -> dict:
    """Feldwerte fuer GET Bearbeiten aus dem gespeicherten Kunden."""
    return formularwerte(
        number=customer.customer_number or "",
        name=customer.name or "",
        address_line1=customer.address_line1 or "",
        address_line2=customer.address_line2 or "",
        zip_code=customer.zip_code or "",
        city=customer.city or "",
        country=customer.country or "",
        vat_id=customer.vat_id or "",
        tax_number=customer.tax_number or "",
        ust_status=customer.ust_status or UST_STATUS_UNGEKLAERT,
        gutschriftempfaenger="1" if customer.gutschriftempfaenger else "",
        email=customer.email or "",
        phone=customer.phone or "",
        notes=customer.notes or "",
        cc_emails=customer.cc_emails or "",
        auftrag_steuer=customer.auftrag_steuer or "",
        kopftext=customer.kopftext or "",
        fusstext=customer.fusstext or "",
        zahlungshinweis=customer.zahlungshinweis or "",
        belegsprache_vorgabe=customer.belegsprache_vorgabe or "",
        is_active="1" if customer.is_active else "0",
        bank_iban=customer.bank_iban or "",
        bank_bic=customer.bank_bic or "",
        bank_name=customer.bank_name or "",
    )


def kundennummer_belegt_fehler(number: str) -> dict[str, str]:
    """Die eine Meldung fuer Vorab-Pruefung und IntegrityError-Wettlauf."""
    return {"customer_number": f"Kundennummer bereits vergeben: {number}"}


def eingaben_pruefen(
    *,
    number: str,
    stamm: dict,
    vorgaben: dict,
    bank_fehler: dict[str, str],
    vat_id: str,
    eintrag,
    nummer_belegt: bool,
) -> dict[str, str]:
    """Sammelt alle Feldfehler; leeres dict heisst speicherbereit."""
    fehler: dict[str, str] = {}
    if nummer_belegt:
        fehler.update(kundennummer_belegt_fehler(number))
    land_fehler = _land_pruefen(stamm["country"])
    if land_fehler:
        fehler["country"] = land_fehler
    ust_fehler = ust_id_maske.pruefen(eintrag, vat_id)
    if ust_fehler:
        fehler["vat_id"] = ust_fehler
    cc_fehler = empfaenger.pruefe(stamm["cc_emails"])
    if cc_fehler:
        fehler["cc_emails"] = cc_fehler
    if "bank_iban" in bank_fehler:
        fehler["bank_iban"] = bank_fehler["bank_iban"]
    if "bank_bic" in bank_fehler:
        fehler["bank_bic"] = bank_fehler["bank_bic"]
    fehler.update(vorgaben_pruefen(
        vorgaben["auftrag_steuer"], vorgaben["belegsprache_vorgabe"],
    ))
    # Eine Quelle fuer die Anzeige-Reihenfolge, unabhaengig von der Sammelreihenfolge.
    geordnet = {name: fehler[name] for name in FELD_REIHENFOLGE if name in fehler}
    for name, msg in fehler.items():
        if name not in geordnet:
            geordnet[name] = msg
    return geordnet


def erstes_fehlerfeld(fehler: dict[str, str]) -> str | None:
    for name in FELD_REIHENFOLGE:
        if name in fehler:
            return name
    return next(iter(fehler), None)
