import http
import mimetypes
import warnings
from contextlib import asynccontextmanager
from datetime import date, timedelta
from decimal import Decimal
from app.zeit import heute as kalender_heute
from fastapi import FastAPI, Request, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.database import get_db
from app.models.company import Company
from app.models.invoice import Invoice
from app.services.customer_guard import CustomerDeleteError
from app.services.invoice_guard import InvoiceStateError
from app.routers import (
    customers, invoices, settings as settings_router, export, setup,
    updates, archive, uebergaben, aufstellungen, gesundheit,
)
from app.dependencies.herkunft import pruefe_herkunft
from app.dependencies.einrichtungstor import (
    anbinden_einrichtungstor,
    erfordere_einrichtung,
)
from app.dependencies.beleg_integration_dep import lade_beleg_integration
from app.dependencies.update_banner_dep import load_update_banner
from app.config import get_settings
from app.installation import is_testinstanz, testinstanz_mail_to
from app.services.audit import register_audit_listeners
from app.services.aufstellung_guard import register_aufstellung_guard
from app.services.customer_guard import register_customer_guard
from app.services.invoice_guard import register_invoice_guard
from app.branding import PRODUCT_NAME, register_branding_globals
from app.darstellung import registriere_darstellungsfilter
from app.services.dashboard_kennzahlen import (
    belegzaehlung,
    bezahlt_im_zeitraum,
    geschaetzte_steuerabgaben,
    gmbh_ruecklage_ytd,
    nettoumsatz_ytd,
    nicht_versendet_anzahl,
    offene_forderungen,
    quartalsbeginn,
    schuldige_umsatzsteuer,
    schuldige_umsatzsteuer_ytd,
    ueberfaellige_forderungen,
    umsatz_abweichung_prozent,
    umsatz_im_zeitraum,
    vorjahres_stichtag,
    vorsteuer_honorargutschriften,
)
from app.services.steuer_ruecklage import steuerruecklage_anteil_prozent
from app.services.steuerkategorie_aufstellung import steuerkategorie_aufstellung

# GoBD: Statusmaschinen-Guards + Audit-Log — Registrierung beim App-Import,
# damit ausnahmslos jede Session (Web, Skripte) erfasst wird.
# Guards ZUERST: sie müssen werfen, bevor der Audit-Listener Pending-Einträge sammelt
# (sonst Geister-Audit-Zeilen beim nächsten Flush nach einem Rollback).
register_invoice_guard()
register_aufstellung_guard()
register_customer_guard()
register_audit_listeners()


# === Startup Validation ===
# Prüft kritische Konfigurationen beim Start der Anwendung.

def validate_startup_config(settings) -> None:
    """Validiert essentielle Konfigurationen beim Anwendungsstart.

    P3: SECRET_KEY muss gesetzt sein (DSGVO/Sicherheit; u. a. Basis der
    Secret-Verschlüsselung at rest). Fehlt er, bricht der Boot bewusst ab.

    Im Normalbetrieb kann das nicht mehr passieren: die Settings holen den
    Schlüssel aus `storage/secret.key` bzw. legen ihn dort an (#99 §5.4). Der
    Check bleibt als letzte Reißleine — er greift, wenn jemand `SECRET_KEY=""`
    erzwingt oder das storage-Volume nicht beschreibbar ist. Deshalb nennt die
    Meldung auch nicht mehr die `.env`: die gibt es beim Piloten nicht.
    """
    if not settings.secret_key:
        raise RuntimeError(
            "SECRET_KEY fehlt und konnte nicht erzeugt werden. Erwartet wird die Datei "
            f"'{settings.storage_path}/secret.key' — ist das storage-Verzeichnis "
            "eingebunden und beschreibbar?"
        )
    if len(settings.secret_key) < 32:
        warnings.warn(
            "SECRET_KEY sollte mindestens 32 Zeichen lang sein für ausreichende Sicherheit.",
            UserWarning,
        )
    if is_testinstanz() and not testinstanz_mail_to():
        raise RuntimeError(
            "INSTALLATION_MODE=testinstanz erfordert TESTINSTANZ_MAIL_TO — "
            "ohne Zieladresse ist kein Mailversand erlaubt (Ketten-Test, keine Live-Kunden)."
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_startup_config(get_settings())
    yield


app = FastAPI(
    title=PRODUCT_NAME, docs_url=None, redoc_url=None, lifespan=lifespan,
    # App-weit statt in 10 TemplateResponse-Aufrufen: jeder Router hält eine
    # eigene Jinja2Templates-Instanz (siehe branding.py), base.html liest aus request.state.
    # `pruefe_herkunft` ZUERST: sie weist eine fremde Anfrage ab, bevor
    # irgendeine Route nachsieht, ob es den angefragten Datensatz gibt — sonst
    # verriete schon die Antwort (403 gegen 404), welche Kennungen vergeben sind.
    # Danach `erfordere_einrichtung` (#218): Umleitung auf /setup ohne Einrichtung.
    dependencies=[
        Depends(pruefe_herkunft),
        Depends(erfordere_einrichtung),
        Depends(load_update_banner),
        Depends(lade_beleg_integration),
    ],
)
anbinden_einrichtungstor(app)
templates = Jinja2Templates(directory="app/templates")
register_branding_globals(templates)
registriere_darstellungsfilter(templates)

# Schriften und JavaScript kommen aus dem eigenen Image statt von fremden CDNs
# (siehe tests/test_oberflaeche_lokal.py).
#
# `mimetypes` kennt WOFF2 in einem schlanken Debian-Image nicht — ohne diese
# Zeile geht eine Binaerdatei als `text/plain` raus. Browser nehmen die Schrift
# trotzdem, aber alles, was dazwischenhaengt, darf Text anders behandeln als
# eine Schriftdatei.
#
# `mount` haengt eine Unteranwendung ein — die App-weite Abhaengigkeit oben
# (`load_update_banner`) laeuft dafuer bewusst NICHT: eine Datenbankabfrage je
# Schriftdatei waere reine Last ohne Nutzen.
mimetypes.add_type("font/woff2", ".woff2")
app.mount("/static", StaticFiles(directory="app/static"), name="static")

app.include_router(customers.router, prefix="/customers", tags=["Kunden"])
app.include_router(invoices.router, prefix="/invoices", tags=["Rechnungen"])
app.include_router(settings_router.router, prefix="/settings", tags=["Einstellungen"])
app.include_router(export.router, prefix="/export", tags=["GoBD-Export"])
# Ohne Prefix: die Route heißt `/archiv` — mit Prefix + "/" würde jeder Aufruf von
# `/archiv` erst über einen 307 auf `/archiv/` laufen.
app.include_router(archive.router, tags=["Archiv"])
app.include_router(updates.router, prefix="/updates", tags=["Updates"])
app.include_router(setup.router, prefix="/setup", tags=["Ersteinrichtung"])
app.include_router(uebergaben.router, prefix="/uebergaben", tags=["Beleg-Integration"])
app.include_router(aufstellungen.router, prefix="/aufstellungen", tags=["Abrechnungsaufstellungen"])
app.include_router(gesundheit.router, tags=["Betrieb"])


# Überschrift und Ersatztext je Statuscode. Starlette setzt ohne eigenen Text die
# englische Standardfloskel ein ("Not Found") — die hat vor einem deutschen
# Rechnungsprogramm nichts verloren.
_UEBERSCHRIFTEN = {
    400: "Das ging so nicht",
    403: "Nicht erlaubt",
    404: "Nicht gefunden",
    405: "Falscher Weg",
    413: "Zu groß",
    422: "Eingabe unvollständig",
}
_ERSATZTEXTE = {
    400: "Die Anfrage war nicht verwendbar. Bitte prüfen Sie Ihre Eingaben.",
    403: "Für diesen Vorgang fehlt die Berechtigung.",
    404: "Diese Seite oder dieser Datensatz wurde nicht gefunden. Möglicherweise "
         "wurde er verworfen oder die Adresse ist veraltet.",
    405: "Diese Adresse nimmt die verwendete Methode nicht entgegen.",
    413: "Die übermittelten Daten sind zu groß.",
    422: "Die übermittelten Felder waren unvollständig oder hatten ein "
         "unerwartetes Format.",
}


@app.exception_handler(StarletteHTTPException)
async def fehlerseite(request: Request, exc: StarletteHTTPException):
    """Abgewiesene Anfragen als Seite ausliefern statt als JSON.

    Rund 45 `raise HTTPException(...)` liegen in den Routern, und ihre Meldungen
    sind fachlich sorgfältig formuliert (§ 14 UStG, Statusmaschine, fail-closed).
    Als `{"detail": "..."}` auf weißem Grund erreichten sie den Menschen nicht:
    ein abgelehnter Formular-POST endete in einer geschweiften Klammer, ohne
    Navigation zurück.

    Bewusst OHNE Inhaltsaushandlung über den `Accept`-Kopf: die Anwendung hat
    keine Schnittstelle für Maschinen (kein `fetch` in den Vorlagen, `docs_url`
    ist abgeschaltet). Zwei Antwortformate hätten nur zur Folge, dass die Tests
    das Format prüfen, das der Mensch nie zu sehen bekommt.
    """
    meldung = exc.detail
    # Starlette füllt `detail` mit der englischen Standardfloskel, wenn beim
    # Werfen kein Text mitgegeben wurde (`HTTPException(404)`).
    if not meldung or meldung == http.HTTPStatus(exc.status_code).phrase:
        meldung = _ERSATZTEXTE.get(exc.status_code, "Die Anfrage konnte nicht "
                                                    "bearbeitet werden.")
    return templates.TemplateResponse(
        request,
        "fehler.html",
        {
            "status": exc.status_code,
            "ueberschrift": _UEBERSCHRIFTEN.get(exc.status_code, "Fehler"),
            "meldung": meldung,
        },
        status_code=exc.status_code,
        # `Allow` bei 405, `WWW-Authenticate` bei 401: die Köpfe gehören zur
        # Antwort, nicht zur Darstellung, und dürfen nicht verlorengehen.
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(RequestValidationError)
async def eingabefehlerseite(request: Request, exc: RequestValidationError):
    """Pydantic-Eingabefehler ebenfalls als Seite.

    Ein zweiter Weg neben `HTTPException`: greift eine Feldprüfung von FastAPI
    (unlesbares Datum in `/export/gobd`, fehlendes Formularfeld), entsteht keine
    `HTTPException`, sondern ein `RequestValidationError`. Ohne diesen Behandler
    käme dieser Weg weiterhin als JSON heraus.

    Der Rohtext von Pydantic wird bewusst NICHT angezeigt: er ist englisch und
    nennt Feldpfade und interne Fehlertypen (`date_from_datetime_parsing`,
    `loc`). Das hilft niemandem, der eine Rechnung schreiben will.
    """
    felder = sorted({
        str(teil)
        for fehler in exc.errors()
        # Der erste Eintrag in `loc` ist die Herkunft ("query", "body"), nicht
        # der Feldname — er würde als Feldbezeichnung nur verwirren.
        for teil in fehler.get("loc", ())[1:]
        if isinstance(teil, str)
    })
    meldung = ("Die Eingabe war nicht verwendbar. Bitte prüfen Sie die Felder "
               "und versuchen Sie es erneut.")
    if felder:
        meldung += " Betroffen: " + ", ".join(felder) + "."
    return templates.TemplateResponse(
        request,
        "fehler.html",
        {"status": 422, "ueberschrift": _UEBERSCHRIFTEN[422], "meldung": meldung},
        status_code=422,
    )


@app.exception_handler(InvoiceStateError)
async def rechnungsstatus_fehler(request: Request, exc: InvoiceStateError):
    return templates.TemplateResponse(
        request,
        "fehler.html",
        {
            "status": 400,
            "ueberschrift": _UEBERSCHRIFTEN[400],
            "meldung": str(exc),
        },
        status_code=400,
    )


@app.exception_handler(CustomerDeleteError)
async def kunden_loesch_fehler(request: Request, exc: CustomerDeleteError):
    return templates.TemplateResponse(
        request,
        "fehler.html",
        {
            "status": 400,
            "ueberschrift": _UEBERSCHRIFTEN[400],
            "meldung": str(exc),
        },
        status_code=400,
    )


@app.get("/", response_class=RedirectResponse)
def root():
    return RedirectResponse(url="/dashboard")


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == 1).first()

    today = kalender_heute()
    month_start = today.replace(day=1)
    if month_start.month == 1:
        previous_month_start = date(month_start.year - 1, 12, 1)
    else:
        previous_month_start = date(month_start.year, month_start.month - 1, 1)
    year_start = today.replace(month=1, day=1)
    prev_year_end = vorjahres_stichtag(today)
    prev_year_start = date(prev_year_end.year, 1, 1)
    quarter_start = quartalsbeginn(today)
    quarter_number = (today.month - 1) // 3 + 1

    zaehlung = belegzaehlung(db)
    from app.services.dashboard_kennzahlen import offene_auszahlungen
    auszahlungen = offene_auszahlungen(db)
    offen = offene_forderungen(db)
    ueberfaellig = ueberfaellige_forderungen(db, today)
    paid_this_month = bezahlt_im_zeitraum(db, month_start, None)
    paid_previous_month = bezahlt_im_zeitraum(db, previous_month_start, month_start)
    revenue_ytd = umsatz_im_zeitraum(db, year_start, None)
    # Halboffen [Vorjahresbeginn, Stichtag + 1 Tag): der Stichtag selbst zaehlt
    # zum Vorjahresfenster, so wie es die inklusive Fassung vor #160 tat.
    revenue_prev_ytd = umsatz_im_zeitraum(db, prev_year_start, prev_year_end + timedelta(days=1))
    revenue_yoy_pct = umsatz_abweichung_prozent(revenue_ytd, revenue_prev_ytd)

    vat_liability_ytd = schuldige_umsatzsteuer_ytd(db, year_start)
    vat_liability_quarter = schuldige_umsatzsteuer(db, quarter_start, None)
    net_revenue_ytd = nettoumsatz_ytd(db, year_start)
    steuer_ruecklage_ytd = gmbh_ruecklage_ytd(net_revenue_ytd, company)
    vorsteuer_honorargutschriften_ytd = vorsteuer_honorargutschriften(db, year_start)
    estimated_tax_ytd = geschaetzte_steuerabgaben(
        vat_liability_ytd, net_revenue_ytd, company, vorsteuer_honorargutschriften_ytd,
    )
    unversendet = nicht_versendet_anzahl(db)

    # Ohne Entwuerfe: Nach einem Auftragslauf verdraengen sie sonst die
    # gestellten Rechnungen. Die Vorlage verweist auf die ausgeblendeten.
    # Ohne verworfene: nie gestellt, auch die Rechnungsliste blendet sie aus (#186).
    # Kein Join auf Customer: er filterte nur, und die Vorlage faengt fehlende Kunden ab.
    recent_invoices = (
        db.query(Invoice)
        .filter(Invoice.status.notin_(("draft", "discarded")))
        .order_by(Invoice.issue_date.desc())
        .limit(10)
        .all()
    )

    return templates.TemplateResponse(request, "dashboard.html", {
        "company": company,
        "total_invoices": zaehlung.gesamt,
        "offene_auszahlungen": auszahlungen,
        "open_invoices": offen.anzahl,
        "open_amount": offen.betrag,
        "draft_count": zaehlung.entwurf,
        "belegzaehlung": zaehlung,
        "ueberfaellig": ueberfaellig,
        "paid_this_month": paid_this_month,
        "paid_previous_month": paid_previous_month,
        "revenue_ytd": revenue_ytd,
        "revenue_prev_ytd": revenue_prev_ytd,
        "revenue_yoy_pct": revenue_yoy_pct,
        "vat_liability_ytd": vat_liability_ytd,
        "vat_liability_quarter": vat_liability_quarter,
        "vat_quarter_label": f"Q{quarter_number} {today.year}",
        # Offenes Ende wie vat_liability_quarter: dieselbe Zeitlogik (#256).
        "steuerzeilen_quartal": steuerkategorie_aufstellung(db, quarter_start, None),
        "steuer_ruecklage_ytd": steuer_ruecklage_ytd,
        "estimated_tax_ytd": estimated_tax_ytd,
        "vorsteuer_honorargutschriften_ytd": vorsteuer_honorargutschriften_ytd,
        "steuer_ruecklage_anteil_prozent": steuerruecklage_anteil_prozent(company),
        "nicht_versendet_anzahl": unversendet,
        "recent_invoices": recent_invoices,
    })
