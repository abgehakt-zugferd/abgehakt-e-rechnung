import uuid
from datetime import datetime, timezone
from urllib.parse import quote
from fastapi import APIRouter, Depends, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.database import get_db
from app.models.customer import Customer
from app.models.company import Company
from app.services.customer_number import next_customer_number
from app.services import formularfehler, kundenformular as kform, ust_id_maske
from app.services.bankverbindung import bank_uebernehmen
from app.services.steuerstatus import UST_STATUS_UNGEKLAERT
from app.branding import register_branding_globals
from app.darstellung import registriere_darstellungsfilter
from app.laender import registriere_laender_globals

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
register_branding_globals(templates)
registriere_darstellungsfilter(templates)
registriere_laender_globals(templates)

_SPEICHER_OK = "/customers?gespeichert=1"


def _render_form(
    request: Request, db: Session, customer, suggested_number: str, werte: dict,
    *, fehler: dict | None = None, error: str | None = None,
    hinweis: str | None = None,
):
    # Firmen-USt-IdNr. hier lesen: GET und POST-Fehler brauchen denselben
    # VIES-Anfrager; Aufrufer sollen ihn nicht einzeln durchreichen (#325-1).
    company = _get_company(db)
    fehler = fehler or {}
    return templates.TemplateResponse(request, "customers/form.html", {
        "customer": customer,
        "suggested_number": suggested_number,
        "werte": werte,
        "fehler": fehler,
        "erstes_fehlerfeld": kform.erstes_fehlerfeld(fehler),
        "error": error,
        "company_vat_id": company.vat_id if company else None,
        "hinweis": hinweis,
    }, status_code=formularfehler.antwort_status(fehler=fehler, meldung=error))


def _number_taken(db: Session, number: str, exclude_id=None) -> bool:
    q = db.query(Customer).filter(Customer.customer_number == number)
    if exclude_id is not None:
        q = q.filter(Customer.id != exclude_id)
    return q.first() is not None


def _get_company(db: Session) -> Company | None:
    return db.query(Company).filter(Company.id == 1).first()


def _form_pakete(
    *, number, name, address_line1, address_line2, zip_code, city, country,
    vat_id, tax_number, ust_status, gutschriftempfaenger, email, cc_emails,
    phone, notes, is_active, auftrag_steuer, kopftext, fusstext,
    zahlungshinweis, belegsprache_vorgabe, bank_iban, bank_bic, bank_name,
):
    werte = kform.formularwerte(
        number=number, name=name, address_line1=address_line1,
        address_line2=address_line2, zip_code=zip_code, city=city,
        country=country, vat_id=vat_id, tax_number=tax_number,
        ust_status=ust_status, gutschriftempfaenger=gutschriftempfaenger,
        email=email, phone=phone, notes=notes, cc_emails=cc_emails,
        auftrag_steuer=auftrag_steuer, kopftext=kopftext, fusstext=fusstext,
        zahlungshinweis=zahlungshinweis, belegsprache_vorgabe=belegsprache_vorgabe,
        is_active=is_active, bank_iban=bank_iban, bank_bic=bank_bic,
        bank_name=bank_name,
    )
    bank = kform.bank_felder(bank_iban, bank_bic, bank_name)
    werte.update(bank[0])
    stamm = dict(
        name=name, address_line1=address_line1, address_line2=address_line2,
        zip_code=zip_code, city=city, country=country, email=email,
        cc_emails=cc_emails, phone=phone, notes=notes, is_active=is_active,
    )
    steuer = dict(
        ust_status=ust_status, gutschriftempfaenger=gutschriftempfaenger,
        tax_number=tax_number,
    )
    vorgaben = dict(
        auftrag_steuer=auftrag_steuer, kopftext=kopftext, fusstext=fusstext,
        zahlungshinweis=zahlungshinweis, belegsprache_vorgabe=belegsprache_vorgabe,
    )
    return werte, bank, stamm, steuer, vorgaben


@router.get("/", response_class=HTMLResponse)
def list_customers(
    request: Request, db: Session = Depends(get_db), q: str = "",
    gespeichert: str = "",
):
    query = db.query(Customer).filter(Customer.deleted_at.is_(None))
    if q:
        query = query.filter(Customer.name.ilike(f"%{q}%"))
    customers = query.order_by(Customer.name).all()
    return templates.TemplateResponse(request, "customers/list.html", {
        "customers": customers, "q": q,
        "gespeichert": gespeichert == "1",
    })


@router.get("/neu", response_class=HTMLResponse)
def new_customer_form(request: Request, db: Session = Depends(get_db)):
    nummer = next_customer_number(db)
    response = _render_form(
        request, db, None, nummer, {"customer_number": nummer},
    )
    # Ohne `no-store` liefert der Zurück-Button das gefüllte Formular aus dem Cache, und
    # erneutes Speichern legt einen ZWEITEN Kunden an. Den bfcache-Pfad ohne Serverfrage
    # deckt das Makro `partials/formular_zurueck_guard.html` in `form.html` ab.
    response.headers["Cache-Control"] = "no-store"
    return response


def _kunde_anlegen(request, db, *, number, werte, bank, stamm, steuer, vorgaben, vat_id):
    bank_werte, bank_fehler = bank
    fehler = kform.eingaben_pruefen(
        number=number, stamm=stamm, vorgaben=vorgaben, bank_fehler=bank_fehler,
        vat_id=vat_id, eintrag=Customer(), nummer_belegt=_number_taken(db, number),
    )
    if fehler:
        return _render_form(request, db, None, number, werte, fehler=fehler)
    customer = Customer()
    # ZUERST pruefen, dann erst etwas setzen (wie settings.py / #322-1).
    # Rueckgabe verworfen: eingaben_pruefen hat dieselbe Pruefung schon bestanden.
    ust_id_maske.uebernehmen(customer, vat_id)
    customer.customer_number = number
    kform.stamm_und_steuer_speichern(customer, **stamm, **steuer)
    kform.vorgaben_speichern(customer, **vorgaben)
    bank_uebernehmen(customer, bank_werte)
    db.add(customer)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _render_form(
            request, db, None, number, werte,
            fehler=kform.kundennummer_belegt_fehler(number),
        )
    return RedirectResponse(url=_SPEICHER_OK, status_code=303)


@router.post("/neu")
def create_customer(
    request: Request, db: Session = Depends(get_db),
    name: str = Form(...), customer_number: str = Form(""),
    address_line1: str = Form(...), address_line2: str = Form(""),
    zip_code: str = Form(...), city: str = Form(...), country: str = Form(...),
    vat_id: str = Form(""), tax_number: str = Form(""),
    ust_status: str = Form(UST_STATUS_UNGEKLAERT), gutschriftempfaenger: str = Form(""),
    email: str = Form(""), cc_emails: str = Form(""), phone: str = Form(""),
    bank_iban: str = Form(""), bank_bic: str = Form(""), bank_name: str = Form(""),
    notes: str = Form(""), is_active: str = Form("1"),
    auftrag_steuer: str = Form(""), kopftext: str = Form(""),
    fusstext: str = Form(""), zahlungshinweis: str = Form(""),
    belegsprache_vorgabe: str = Form(""),
):
    number = customer_number.strip() or next_customer_number(db)
    werte, bank, stamm, steuer, vorgaben = _form_pakete(
        number=number, name=name, address_line1=address_line1,
        address_line2=address_line2, zip_code=zip_code, city=city,
        country=country, vat_id=vat_id, tax_number=tax_number,
        ust_status=ust_status, gutschriftempfaenger=gutschriftempfaenger,
        email=email, cc_emails=cc_emails, phone=phone, notes=notes,
        is_active=is_active, auftrag_steuer=auftrag_steuer, kopftext=kopftext,
        fusstext=fusstext, zahlungshinweis=zahlungshinweis,
        belegsprache_vorgabe=belegsprache_vorgabe,
        bank_iban=bank_iban, bank_bic=bank_bic, bank_name=bank_name,
    )
    return _kunde_anlegen(
        request, db, number=number, werte=werte, bank=bank,
        stamm=stamm, steuer=steuer, vorgaben=vorgaben, vat_id=vat_id,
    )


@router.get("/{customer_id}/bearbeiten", response_class=HTMLResponse)
def edit_customer_form(customer_id: uuid.UUID, request: Request, db: Session = Depends(get_db),
                       vies_error: str = ""):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(404, "Kunde nicht gefunden")
    error = vies_error.strip() or None
    hinweis = None
    if not error:
        # Bestandshinweis nur beim GET: auf der Fehlerseite zaehlt die Eingabe.
        error, hinweis = ust_id_maske.meldung_beim_oeffnen(customer.vat_id)
    return _render_form(
        request, db, customer, "", kform.werte_aus_kunde(customer),
        error=error, hinweis=hinweis,
    )


def _kunde_aktualisieren(
    request, db, customer, *, number, werte, bank, stamm, steuer, vorgaben,
    vat_id, danach_vies=False,
):
    bank_werte, bank_fehler = bank
    nummer_belegt = (
        number != customer.customer_number
        and _number_taken(db, number, exclude_id=customer.id)
    )
    fehler = kform.eingaben_pruefen(
        number=number, stamm=stamm, vorgaben=vorgaben, bank_fehler=bank_fehler,
        vat_id=vat_id, eintrag=customer, nummer_belegt=nummer_belegt,
    )
    if fehler:
        return _render_form(request, db, customer, "", werte, fehler=fehler)
    # ZUERST pruefen, dann erst etwas setzen (wie settings.py / #322-1).
    # Rueckgabe verworfen: eingaben_pruefen hat dieselbe Pruefung schon bestanden.
    ust_id_maske.uebernehmen(customer, vat_id)
    customer.customer_number = number
    kform.stamm_und_steuer_speichern(customer, **stamm, **steuer)
    kform.vorgaben_speichern(customer, **vorgaben)
    bank_uebernehmen(customer, bank_werte)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        db.refresh(customer)
        return _render_form(
            request, db, customer, "", werte,
            fehler=kform.kundennummer_belegt_fehler(number),
        )
    if danach_vies:
        return _vies_nach_speichern(db, customer)
    return RedirectResponse(url=_SPEICHER_OK, status_code=303)


def _vies_nach_speichern(db, customer):
    """Erst nach erfolgreichem Speichern und bestaetigter Einwilligung (#274)."""
    ziel = f"/customers/{customer.id}/bearbeiten"
    company = _get_company(db)
    meldung = ust_id_maske.vies_pruefen(customer, company.vat_id if company else None)
    if meldung:
        return RedirectResponse(
            url=f"{ziel}?vies_error={quote(meldung)}", status_code=303,
        )
    db.commit()
    return RedirectResponse(url=ziel, status_code=303)


@router.post("/{customer_id}/bearbeiten")
def update_customer(
    request: Request, customer_id: uuid.UUID, db: Session = Depends(get_db),
    name: str = Form(...), customer_number: str = Form(""),
    address_line1: str = Form(...), address_line2: str = Form(""),
    zip_code: str = Form(...), city: str = Form(...), country: str = Form(...),
    vat_id: str = Form(""), tax_number: str = Form(""),
    ust_status: str = Form(UST_STATUS_UNGEKLAERT), gutschriftempfaenger: str = Form(""),
    email: str = Form(""), cc_emails: str = Form(""), phone: str = Form(""),
    bank_iban: str = Form(""), bank_bic: str = Form(""), bank_name: str = Form(""),
    notes: str = Form(""), is_active: str = Form("1"),
    auftrag_steuer: str = Form(""), kopftext: str = Form(""),
    fusstext: str = Form(""), zahlungshinweis: str = Form(""),
    belegsprache_vorgabe: str = Form(""),
    danach_vies: str = Form(""), bestaetigt: str = Form(""),
):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(404, "Kunde nicht gefunden")
    if danach_vies == "1" and bestaetigt != "1":
        raise HTTPException(400, "Einwilligung erforderlich")
    number = customer_number.strip() or customer.customer_number
    werte, bank, stamm, steuer, vorgaben = _form_pakete(
        number=number, name=name, address_line1=address_line1,
        address_line2=address_line2, zip_code=zip_code, city=city,
        country=country, vat_id=vat_id, tax_number=tax_number,
        ust_status=ust_status, gutschriftempfaenger=gutschriftempfaenger,
        email=email, cc_emails=cc_emails, phone=phone, notes=notes,
        is_active=is_active, auftrag_steuer=auftrag_steuer, kopftext=kopftext,
        fusstext=fusstext, zahlungshinweis=zahlungshinweis,
        belegsprache_vorgabe=belegsprache_vorgabe,
        bank_iban=bank_iban, bank_bic=bank_bic, bank_name=bank_name,
    )
    return _kunde_aktualisieren(
        request, db, customer, number=number, werte=werte, bank=bank,
        stamm=stamm, steuer=steuer, vorgaben=vorgaben, vat_id=vat_id,
        danach_vies=danach_vies == "1",
    )


@router.post("/{customer_id}/loeschen")
def delete_customer(customer_id: uuid.UUID, db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(404, "Kunde nicht gefunden")
    customer.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return RedirectResponse(url="/customers", status_code=303)
