"""POST-Felder der Firmenmaske als FastAPI-Depends (422 bei fehlenden Pflichtfeldern)."""
from __future__ import annotations

from fastapi import Form

from app.services import firmenformular
from app.services.invoice_number import DEFAULT_INVOICE_PREFIX
from app.services.steuer_ruecklage import (
    DEFAULT_GEWERBE_HEBESATZ,
    DEFAULT_KST_PERCENT,
    DEFAULT_SOLI_AUF_KST_PERCENT,
)

# normalize(): Form-Default bleibt "15"/"5.5", nicht "15.00"/"5.50" aus str(Decimal).
_KST_FORM = str(DEFAULT_KST_PERCENT.normalize())
_SOLI_FORM = str(DEFAULT_SOLI_AUF_KST_PERCENT.normalize())
_HEBESATZ_FORM = str(DEFAULT_GEWERBE_HEBESATZ)


def firma_post(
    name: str = Form(...),
    address_line1: str = Form(...),
    address_line2: str = Form(""),
    zip_code: str = Form(...),
    city: str = Form(...),
    country: str = Form(...),
    tax_number: str = Form(""),
    vat_id: str = Form(""),
    email: str = Form(""),
    phone: str = Form(""),
    contact_name: str = Form(""),
    bank_iban: str = Form(""),
    bank_bic: str = Form(""),
    bank_name: str = Form(""),
    rechtsform: str = Form(""),
    sitz: str = Form(""),
    registergericht: str = Form(""),
    registernummer: str = Form(""),
    vertretung: str = Form(""),
    aufsichtsrat_vorsitz: str = Form(""),
    invoice_prefix: str = Form(DEFAULT_INVOICE_PREFIX),
    invoice_year_in_number: str = Form(""),  # nicht angehakt: Browser sendet nichts = aus
    payment_terms_default: str = Form(""),
    payment_terms_default_en: str = Form(""),
    kst_satz_percent: str = Form(_KST_FORM),
    soli_auf_kst_percent: str = Form(_SOLI_FORM),
    gewerbe_hebesatz: str = Form(_HEBESATZ_FORM),
    danach_vies: str = Form(""),
    bestaetigt: str = Form(""),
) -> tuple[dict, str, str]:
    werte = firmenformular.formularwerte(
        name=name, address_line1=address_line1, address_line2=address_line2,
        zip_code=zip_code, city=city, country=country, tax_number=tax_number,
        vat_id=vat_id, email=email, phone=phone, contact_name=contact_name,
        bank_iban=bank_iban, bank_bic=bank_bic, bank_name=bank_name,
        rechtsform=rechtsform, sitz=sitz, registergericht=registergericht,
        registernummer=registernummer, vertretung=vertretung,
        aufsichtsrat_vorsitz=aufsichtsrat_vorsitz, invoice_prefix=invoice_prefix,
        invoice_year_in_number=invoice_year_in_number,
        payment_terms_default=payment_terms_default,
        payment_terms_default_en=payment_terms_default_en,
        kst_satz_percent=kst_satz_percent,
        soli_auf_kst_percent=soli_auf_kst_percent,
        gewerbe_hebesatz=gewerbe_hebesatz,
    )
    return werte, danach_vies, bestaetigt
