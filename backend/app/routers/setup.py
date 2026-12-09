"""Ersteinrichtung (#4, #99 §4.1).

Die Einrichtung ist ein Tor, kein Hinweis: solange sie offen ist, führt der
Einstieg hierher. Ein wegklickbarer Banner auf dem Dashboard hätte die Nutzerin
mit leeren Firmendaten weiterarbeiten lassen — und leere Firmendaten stehen
anschließend im PDF und in der rechtlich maßgeblichen ZUGFeRD-XML.

Stammdaten prueft und speichert dieselbe Quelle wie die Firmenmaske
(firmenformular.stammdaten_*); nur Einrichtungspflichten kommen dazu.
"""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.branding import register_branding_globals
from app.darstellung import registriere_darstellungsfilter
from app.laender import registriere_laender_globals
from app.database import get_db
from app.models.company import Company
from app.services.adresse import ANSCHRIFT_PFLICHTFELDER
from app.services import firmenformular
from app.services.ersteinrichtung import (
    einrichtung_abschliessen,
    einrichtung_feldfehler,
)
from app.services.formularfehler import erstes_fehlerfeld, fehler_ordnen
from app.services.pflichtangaben import RECHTSFORMEN

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
register_branding_globals(templates)
registriere_darstellungsfilter(templates)
registriere_laender_globals(templates)

FREIE_FELDER = ("address_line2", "country", "tax_number", "vat_id",
                "email", "phone", "bank_iban", "bank_bic", "bank_name",
                "rechtsform", "sitz", "registergericht", "registernummer",
                "vertretung", "aufsichtsrat_vorsitz")

# Reihenfolge fuer Zusammenfassung und Autofocus (Einrichtungsformular).
FELD_REIHENFOLGE = (
    "name", "address_line1", "zip_code", "city", "country", "rechtsform",
    "registergericht", "registernummer", "vertretung", "aufsichtsrat_vorsitz",
    "tax_number", "vat_id", "bank_iban", "bank_bic",
)


def _company(db: Session) -> Company | None:
    return db.query(Company).filter(Company.id == 1).first()


def _werte_aus_form(form) -> dict:
    return {
        feld: (form.get(feld) or "").strip()
        for feld in ANSCHRIFT_PFLICHTFELDER + FREIE_FELDER
    }


def _probe(werte: dict) -> Company:
    probe = Company(**{feld: werte[feld] or None for feld in werte})
    probe.city = werte["city"]
    return probe


def _werte_aus_firma(company: Company | None) -> dict:
    felder = ANSCHRIFT_PFLICHTFELDER + FREIE_FELDER
    if company is None:
        return {feld: "" for feld in felder}
    return {feld: getattr(company, feld) or "" for feld in felder}


@router.get("", response_class=HTMLResponse)
def formular(request: Request, db: Session = Depends(get_db)):
    company = _company(db)
    return templates.TemplateResponse(request, "setup/index.html", {
        "company": company,
        "werte": _werte_aus_firma(company),
        "rechtsformen": RECHTSFORMEN,
        "fehler": {},
        "erstes_fehlerfeld": None,
    })


@router.post("")
async def speichern(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    werte = _werte_aus_form(form)
    company = _company(db)
    eintrag = company if company is not None else Company(id=1)

    # Stammdaten (Format) und Einrichtungsluecken (Steuer ODER USt, Register):
    # eine nicht-leere, aber formatfalsche USt-IdNr. erfuellt die Luecke, nicht die Maske.
    fehler = firmenformular.stammdaten_pruefen(werte=werte, eintrag=eintrag)
    for feld, meldung in einrichtung_feldfehler(_probe(werte)).items():
        fehler.setdefault(feld, meldung)
    fehler = fehler_ordnen(fehler, FELD_REIHENFOLGE)
    if fehler:
        return _mit_fehler(request, db, werte, fehler)

    if company is None:
        # Migration 001 legt die Zeile an; fehlt sie trotzdem, ist die Einrichtung
        # der richtige Ort, sie zu erzeugen — nicht der Ort zum Abstürzen.
        company = Company(id=1)
        db.add(company)
    if (meldung := firmenformular.stammdaten_uebernehmen(company, werte)):
        return _mit_fehler(request, db, werte, {"vat_id": meldung})
    einrichtung_abschliessen(company)
    db.commit()

    return RedirectResponse("/dashboard", status_code=303)


def _mit_fehler(request: Request, db: Session, werte: dict, fehler: dict):
    """400 statt Redirect: die Einrichtung bleibt offen, die Eingaben stehen noch da."""
    return templates.TemplateResponse(request, "setup/index.html", {
        "company": _company(db),
        "werte": werte,
        "rechtsformen": RECHTSFORMEN,
        "fehler": fehler,
        "erstes_fehlerfeld": erstes_fehlerfeld(fehler, FELD_REIHENFOLGE),
    }, status_code=400)
