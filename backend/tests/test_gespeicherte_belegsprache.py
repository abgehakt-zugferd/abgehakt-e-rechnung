"""#340 Teil B: Gespeicherter Sprachwert an einer Stelle (337-5).

None am Beleg oder in der Kundenvorgabe bleibt Deutsch (Bestand vor Migration
015 bzw. NULL = Firmensprache). Leer oder fremd wirft ueberall
UnknownDocumentLanguageError, nicht still Deutsch wie bisher an den
or-"de"-Stellen.
"""
from __future__ import annotations

import re
import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.models.invoice import Invoice, InvoiceItem
from app.services.belegsprache import (
    UnknownDocumentLanguageError,
    belegdarstellung,
    darstellung,
)
from app.services.belegsprache.zahlungshinweis import zahlungstext_vor_finalisieren
from app.services.storno import build_storno
from app.services.zugferd_xml.parteien import seller_legal_xml
from app.services.zugferd_xml.steuerbefreiung import exemption_reason
from tests.factories import PFLICHTANGABEN_PROBE, company_stub, item_stub, zugferd_invoice_stub
from tests.helpers.quelltext_lint import APP as _APP
from tests.helpers.quelltext_lint import (
    py_zeilen_ohne_kommentar as _py_zeilen_ohne_kommentar,
)

_OR_DE = re.compile(r"""or\s+["']de["']""")


def _firma():
    return company_stub(**PFLICHTANGABEN_PROBE)


def _storno_original(*, document_language):
    inv = Invoice(
        invoice_number="RE-2026-001",
        customer_id=uuid.uuid4(),
        issue_date=date(2026, 6, 11),
        due_date=date(2026, 6, 25),
        delivery_date=date(2026, 6, 10),
        currency="EUR",
        zugferd_profile="EN16931",
        tax_category="S",
        document_language=document_language,
        net_total=Decimal("1000.00"),
        tax_total=Decimal("190.00"),
        gross_total=Decimal("1190.00"),
        status="issued",
    )
    inv.id = uuid.uuid4()
    inv.items = [
        InvoiceItem(
            position=1, description="Beratung", unit="Stunde",
            quantity=Decimal("10.0000"), unit_price=Decimal("100.0000"),
            tax_rate=Decimal("19.00"), net_amount=Decimal("1000.00"),
            tax_amount=Decimal("190.00"), gross_amount=Decimal("1190.00"),
        )
    ]
    return inv


def test_gespeicherte_belegsprache_none_ist_deutsch_en_bleibt():
    from app.services.belegsprache import gespeicherte_belegsprache

    assert gespeicherte_belegsprache(None) == "de"
    assert gespeicherte_belegsprache("de") == "de"
    assert gespeicherte_belegsprache("en") == "en"
    assert gespeicherte_belegsprache(None) == gespeicherte_belegsprache("de")


@pytest.mark.parametrize("wert", ["", "fr", "DE", "deutsch"])
def test_gespeicherte_belegsprache_leer_und_fremd_werfen(wert):
    from app.services.belegsprache import gespeicherte_belegsprache

    with pytest.raises(UnknownDocumentLanguageError):
        gespeicherte_belegsprache(wert)


def test_leere_belegsprache_bricht_bt33_seller_legal():
    with pytest.raises(UnknownDocumentLanguageError):
        seller_legal_xml(_firma(), zugferd_invoice_stub(document_language=""))


def test_leere_belegsprache_bricht_steuerbefreiung():
    inv = zugferd_invoice_stub(
        document_language="",
        tax_category="O",
        items=[item_stub(
            tax_rate=Decimal("0.00"), tax_amount=Decimal("0.00"),
            gross_amount=Decimal("200.00"),
        )],
        net_total=Decimal("200.00"), tax_total=Decimal("0.00"),
        gross_total=Decimal("200.00"),
    )
    with pytest.raises(UnknownDocumentLanguageError):
        exemption_reason(inv)


def test_leere_belegsprache_bricht_zahlungshinweis():
    inv = SimpleNamespace(
        document_language="",
        payment_terms="Freitext Probe",
        customer=None,
        invoice_type=None,
        due_date=None,
        issue_date=date(2026, 6, 11),
        uebergabe_beleg_id=None,
    )
    firma = company_stub(
        payment_terms_default="Zahlbar in 14 Tagen.",
        payment_terms_default_en="Payable within 14 days.",
    )
    with pytest.raises(UnknownDocumentLanguageError):
        zahlungstext_vor_finalisieren(inv, firma)


def test_leere_belegsprache_bricht_storno_text():
    with pytest.raises(UnknownDocumentLanguageError):
        build_storno(_storno_original(document_language=""), "RE-S", date(2026, 7, 7))


def test_none_am_beleg_ist_wie_de_an_bt33_und_storno():
    firma = _firma()
    none_xml = seller_legal_xml(firma, zugferd_invoice_stub(document_language=None))
    de_xml = seller_legal_xml(firma, zugferd_invoice_stub(document_language="de"))
    assert none_xml == de_xml
    assert "Registergericht" in none_xml

    none_storno = build_storno(
        _storno_original(document_language=None), "RE-N", date(2026, 7, 7),
    )
    de_storno = build_storno(
        _storno_original(document_language="de"), "RE-D", date(2026, 7, 7),
    )
    assert none_storno.notes == de_storno.notes
    assert none_storno.notes.startswith("Storno zur Rechnung")


def test_en_bleibt_englisch_an_bt33_und_storno():
    xml = seller_legal_xml(_firma(), zugferd_invoice_stub(document_language="en"))
    assert "Register court" in xml
    assert "Registergericht" not in xml

    storno = build_storno(
        _storno_original(document_language="en"), "RE-E", date(2026, 7, 7),
    )
    assert storno.notes.startswith("Cancellation of invoice")
    assert storno.document_language == "en"


def test_belegdarstellung_none_deutsch_leer_wirft():
    assert belegdarstellung(SimpleNamespace(document_language=None)) is darstellung("de")
    assert belegdarstellung(SimpleNamespace(document_language="de")) is darstellung("de")
    assert belegdarstellung(SimpleNamespace(document_language="en")) is darstellung("en")
    with pytest.raises(UnknownDocumentLanguageError):
        belegdarstellung(SimpleNamespace(document_language=""))


def test_app_ohne_or_de_fallback():
    """Gespeicherter Sprachwert: kein stilles or-"de" mehr in app/."""
    treffer = []
    for pfad in sorted(_APP.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        for z in _py_zeilen_ohne_kommentar(pfad):
            if _OR_DE.search(z):
                treffer.append(f"{rel}: {z.strip()}")
    assert treffer == [], treffer


# ── Nachtrag aus der Durchsicht von #346 ────────────────────────────────────

def _mail_beleg(sprache):
    return SimpleNamespace(
        invoice_number="RE-2026-001", document_language=sprache,
        gross_total=Decimal("100.00"), currency="EUR", due_date=date(2026, 9, 28),
        customer=SimpleNamespace(name="Kunde GmbH"),
    )


def _mail_firma():
    return SimpleNamespace(name="Firma Probe", address_line1="Weg 1",
                           zip_code="10115", city="Berlin")


def _mail_config():
    return SimpleNamespace(mail_betreff_de=None, mail_text_de=None,
                           mail_betreff_en=None, mail_text_en=None)


def test_mails_lesen_none_wie_de_und_werfen_bei_leer():
    """346-1: Rechnungs- und Buchhaltungsmail folgen derselben Regel wie PDF und XML."""
    from app.services import mailtext

    for bauen in (
        lambda b: mailtext.rechnungsmail(b, _mail_firma(), _mail_config()),
        lambda b: mailtext.buchhaltungsmail(b, _mail_firma()),
    ):
        assert bauen(_mail_beleg(None)) == bauen(_mail_beleg("de"))
        with pytest.raises(UnknownDocumentLanguageError):
            bauen(_mail_beleg(""))


def test_bearbeiten_repariert_leeren_sprachwert_mit_formularwert():
    """346-2: Schickt das Formular eine gueltige Sprache, darf ein kaputter
    gespeicherter Wert das Speichern nicht blockieren; Bearbeiten ist der
    Reparaturweg. Ausgewertet wird der gespeicherte Wert nur, wenn das Feld fehlt."""
    from fastapi import HTTPException

    from app.routers.invoices.formular_lesen import belegsprache_aus_form

    assert belegsprache_aus_form({"document_language": "en"}, gespeichert="") == "en"
    assert belegsprache_aus_form({}, gespeichert=None) == "de"
    assert belegsprache_aus_form({}, gespeichert="en") == "en"
    with pytest.raises(HTTPException) as fehler:
        belegsprache_aus_form({}, gespeichert="")
    assert fehler.value.status_code == 400


def test_bearbeiten_reicht_den_rohwert_durch():
    """346-2 am Aufrufer: sprache_und_zahlung_uebernehmen wertet den gespeicherten
    Wert nicht vorab aus. Lint, weil der Aufruf sonst nur ueber die ganze Maske
    erreichbar ist."""
    pfad = _APP / "routers" / "invoices" / "formular_bearbeiten.py"
    zeilen = " ".join(_py_zeilen_ohne_kommentar(pfad))
    assert "gespeichert=invoice.document_language" in zeilen
    assert "gespeicherte_belegsprache(invoice.document_language)" not in zeilen


def test_kundenvorgabe_geht_unveraendert_in_die_vorbelegung():
    """346-3: Die Vorbelegung macht aus einer leeren Vorgabe kein None (= Deutsch);
    beurteilt wird erst in gespeicherte_belegsprache."""
    from app.models.customer import Customer
    from app.services import kundenvorgaben

    for wert in (None, "de", "en", ""):
        kunde = Customer(customer_number="K-1", name="Kunde", address_line1="Weg 1",
                         zip_code="10115", city="Berlin", country="DE",
                         belegsprache_vorgabe=wert)
        assert kundenvorgaben.entwurfs_vorbelegung(kunde).belegsprache == wert
