from fastapi import APIRouter, Depends, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from app.database import get_db
from app.services import datev_email, empfaenger, firmenformular, formularfehler, mailtext
from app.routers import settings_mailtext
from app.routers.settings_firma_post import firma_post
from app.routers.settings_zeilen import get_or_create_app_config, get_or_create_company
from app.services import ust_id_maske
from app.services.ersteinrichtung import einrichtung_nachziehen
from app.services.pflichtangaben import RECHTSFORMEN, pflichtangaben
from app.services.protokoll import PROTOKOLL_VERSION
from app.services.steuer_ruecklage import (
    gewerbe_hebesatz as ruecklage_hebesatz,
    kst_satz_percent as ruecklage_kst,
    soli_auf_kst_percent as ruecklage_soli,
)
from app.branding import register_branding_globals
from app.darstellung import registriere_darstellungsfilter
from app.laender import registriere_laender_globals

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
register_branding_globals(templates)
registriere_darstellungsfilter(templates)
registriere_laender_globals(templates)


def _pflicht_hinweis(company) -> str | None:
    """Was das Stellen noch sperrt, in denselben Worten wie der Validator."""
    luecke = pflichtangaben(company).luecke()
    return f"Noch nicht stellbar, es fehlt: {luecke}" if luecke else None


@router.get("/", response_class=HTMLResponse)
def settings_page(
    request: Request,
    db: Session = Depends(get_db),
    saved: bool = False,
    error: str = "",
    mail_werte: dict | None = None,
    mail_fehler: dict | None = None,
    werte: dict | None = None,
    fehler: dict | None = None,
    datev_werte: dict | None = None,
    datev_fehler: dict | None = None,
):
    company = get_or_create_company(db)
    config = get_or_create_app_config(db)  # Template braucht ihn für die CC-Vorbelegung (#147)
    from app.config import get_settings
    cfg = get_settings()
    # Effektive Konfiguration (DB überschreibt .env) – das Template zeigt genau die Werte,
    # die auch beim Versand verwendet werden, statt DB und .env inkonsistent zu mischen.
    effective = datev_email._get_effective_smtp_config(db)
    mail_werte = settings_mailtext.mail_form_werte(config, mail_werte)
    fehler = fehler or {}
    datev_fehler = datev_fehler or {}
    werte = werte if werte is not None else firmenformular.werte_aus_firma(company)
    # `or ""`: nullbare Spalten. Sonst rendert Jinja bei NULL den String "None",
    # und das naechste Absenden speichert ihn als echte Adresse.
    datev_werte = datev_werte if datev_werte is not None else {
        "datev_bcc_email": effective.datev_bcc_email or "",
        "invoice_cc_email": config.invoice_cc_email or "",
    }
    return templates.TemplateResponse(request, "settings/index.html", {
        "company": company,
        "rechtsformen": RECHTSFORMEN,
        "pflicht_hinweis": _pflicht_hinweis(company),
        "config": config,
        "effective": effective,
        "cfg": cfg,
        "protokoll_version": PROTOKOLL_VERSION,
        # Geltende Ruecklage-Saetze statt der rohen Spalten: eine Firmenzeile ohne
        # Werte wuerde sonst `None` in die Felder schreiben.
        "ruecklage": {
            "kst": ruecklage_kst(company),
            "soli": ruecklage_soli(company),
            "hebesatz": ruecklage_hebesatz(company),
        },
        "werte": werte,
        "fehler": fehler,
        "erstes_fehlerfeld": firmenformular.erstes_fehlerfeld(fehler),
        "saved": saved,
        "error": error,
        "mail_werte": mail_werte,
        "mail_fehler": mail_fehler or {},
        "mail_platzhalter": mailtext.PLATZHALTER,
        "datev_werte": datev_werte,
        "datev_fehler": datev_fehler,
        "erstes_datev_fehlerfeld": next(iter(datev_fehler), None),
    }, status_code=formularfehler.antwort_status(
        fehler, mail_fehler or {}, datev_fehler,
    ))


@router.post("/firma")
def save_company(
    request: Request,
    post: tuple[dict, str, str] = Depends(firma_post),
    db: Session = Depends(get_db),
):
    werte, danach_vies, bestaetigt = post
    if danach_vies == "1" and bestaetigt != "1":
        raise HTTPException(400, "Einwilligung erforderlich")
    # ZUERST prüfen, dann erst etwas setzen: der Präfix wird Teil des Dateinamens
    # im GoBD-Archiv (`storage/pdfs/{nummer}.pdf`). Ein Wert mit `/` oder `..`
    # schöbe den Beleg aus dem Archiv heraus, während die Datenbank „gestellt"
    # sagt. Würde erst am Ende geprüft, hingen die übrigen Zuweisungen bereits in
    # der Sitzung und ein späterer Commit an anderer Stelle nähme sie mit.
    company = get_or_create_company(db)
    fehler = firmenformular.eingaben_pruefen(werte=werte, eintrag=company)
    if fehler:
        return settings_page(request, db, saved=False, werte=werte, fehler=fehler)
    # ZUERST pruefen, dann erst etwas setzen (siehe Kommentar oben zum Praefix).
    if (meldung := firmenformular.speichern(company, werte)):
        return settings_page(
            request, db, saved=False, werte=werte, fehler={"vat_id": meldung},
        )
    einrichtung_nachziehen(company)
    db.commit()
    if danach_vies == "1":
        return _vies_nach_speichern(request, db, company)
    return RedirectResponse(url="/settings?saved=true", status_code=303)


def _vies_nach_speichern(request, db, company):
    """Erst nach erfolgreichem Speichern und bestaetigter Einwilligung (#274)."""
    meldung = ust_id_maske.vies_pruefen(company)
    if meldung:
        return settings_page(request, db, saved=True, error=meldung)
    db.commit()
    return RedirectResponse(url="/settings", status_code=303)


@router.post("/beleg-integration")
def speichere_beleg_integration(aktiv: str = Form(default=""), db: Session = Depends(get_db)):
    """Der Schalter (#22). Ohne Haken kommt das Feld gar nicht mit - genau das
    ist "aus"; ein fehlendes Formularfeld darf hier nicht "unveraendert" heissen."""
    config = get_or_create_app_config(db)
    config.beleg_integration_aktiv = aktiv == "1"
    db.commit()
    return RedirectResponse(url="/settings/?saved=true", status_code=303)


@router.post("/smtp")
def save_smtp(
    smtp_host: str = Form(""),
    smtp_port: int = Form(587),
    smtp_user: str = Form(""),
    smtp_password: str = Form(""),
    smtp_from: str = Form(""),
    # Default False: eine abgewählte HTML-Checkbox sendet kein Feld – nur so lässt
    # sich TLS über die UI wieder deaktivieren.
    smtp_use_tls: bool = Form(False),
    db: Session = Depends(get_db),
):
    config = get_or_create_app_config(db)
    host = smtp_host.strip() if smtp_host else None
    config.smtp_host = host
    # Ohne Host gilt die DB-SMTP-Konfiguration als nicht gesetzt: auch den Port leeren,
    # damit die effektive Konfiguration sauber auf die .env zurückfällt (kein stale Port).
    config.smtp_port = smtp_port if host else None
    config.smtp_user = smtp_user.strip() if smtp_user else None
    if smtp_password:  # nur bei neuer Eingabe überschreiben – verschlüsselt ablegen
        from app.services import crypto
        config.smtp_password = crypto.encrypt(smtp_password)
    config.smtp_from = smtp_from.strip() if smtp_from else None
    config.smtp_use_tls = smtp_use_tls
    db.commit()
    return RedirectResponse(url="/settings?saved=true", status_code=303)


@router.post("/datev")
def save_datev(
    request: Request,
    datev_bcc_email: str = Form(""),
    invoice_cc_email: str = Form(""),
    db: Session = Depends(get_db),
):
    # Vor dem Anlegen der Zeile prüfen (#58): eine abgelehnte Eingabe darf nichts
    # schreiben, auch nicht die DATEV-Adresse aus demselben Formular.
    werte = {
        "datev_bcc_email": datev_bcc_email,
        "invoice_cc_email": invoice_cc_email,
    }
    cc_fehler = empfaenger.pruefe(invoice_cc_email)
    if cc_fehler:
        return settings_page(
            request,
            db,
            saved=False,
            datev_werte=werte,
            datev_fehler={"invoice_cc_email": cc_fehler},
        )
    config = get_or_create_app_config(db)
    config.datev_bcc_email = datev_bcc_email.strip() if datev_bcc_email else None
    # Leer heißt „keine Kopie" — NULL, nicht der leere String (#147). Mehrere
    # Adressen sind zulässig (#58); gespeichert wird die kanonische Schreibweise.
    config.invoice_cc_email = empfaenger.normalisiere(invoice_cc_email) or None
    db.commit()
    return RedirectResponse(url="/settings?saved=true", status_code=303)


@router.post("/smtp-test")
def test_smtp(test_email: str = Form(...), db: Session = Depends(get_db)):
    try:
        datev_email.send_test_email(test_email, db)
        return RedirectResponse(url="/settings?saved=true", status_code=303)
    except datev_email.EmailError as e:
        return RedirectResponse(url=f"/settings?error={str(e)}", status_code=303)


settings_mailtext.register(router, settings_page, get_or_create_app_config)
