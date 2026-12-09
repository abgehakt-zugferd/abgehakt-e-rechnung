"""D-7/D-8/D-9: Geldbetrag, Zeitstempel und Leistungsmonat aus einer Quelle.

Oeffentliche Grenzen: anzeigefelder/zeile_aus_urteil (Belegliste),
Aufstellungs-PDF-Kopf, Aufstellungs-Detail/Liste (Route), Kundenvorgaben-Kopftext.
"""
from datetime import date, datetime, timezone
from types import SimpleNamespace

from app.models.company import Company
from app.models.customer import Customer
from app.services.aufstellung_pdf import erzeuge_pdf
from app.services.kundenvorgaben import entwurfs_vorbelegung
from app.services.uebergabe_listenzeile import anzeigefelder, zeile_aus_urteil
from tests.factories_aufstellung import orm_anlage, orm_aufstellung, speichere_aufstellung
from tests.helpers.pdf import text
from tests.probe_daten import STEUER_PROBE_ELF, UST_DE_PROBE


def test_d7_summe_mit_tausenderpunkt():
    felder = anzeigefelder(
        {
            "kunde": {"anzeigename": "Probe"},
            "leistungszeitraum": {"von": "2026-07-01"},
            "summe": {"netto": "2501.38"},
            "waehrung": "EUR",
        },
        "rechnungsauftrag",
    )
    assert felder["summe"] == "2.501,38 EUR"


def test_d7_summe_kaufmaennisch_gerundet():
    felder = anzeigefelder(
        {
            "kunde": {"anzeigename": "Probe"},
            "leistungszeitraum": {"von": "2026-07-01"},
            "summe": {"netto": "2.685"},
        },
        "rechnungsauftrag",
    )
    assert felder["summe"] == "2,69"


def test_d8_erzeugt_am_in_ortszeit():
    urteil = SimpleNamespace(
        erzeugt_am=datetime(2026, 10, 15, 23, 30, tzinfo=timezone.utc),
        gegenstand="",
        zeitraum="",
        summe="",
    )
    zeile = zeile_aus_urteil("probe.json", urteil)
    assert zeile["erzeugt_am"] == "16.10.2026 01:30"


def test_d8_ohne_erzeugt_am_bleibt_leer():
    urteil = SimpleNamespace(
        erzeugt_am=None, gegenstand="", zeitraum="", summe="",
    )
    assert zeile_aus_urteil("probe.json", urteil)["erzeugt_am"] == ""


def _firma():
    return Company(
        id=1, name="Probe Handwerk GmbH", address_line1="Probe Straße 1",
        zip_code="12345", city="Probestadt", email="info@example.de",
        phone="+49 111", vat_id=UST_DE_PROBE, tax_number=STEUER_PROBE_ELF,
        country="DE",
    )


def test_d9_pdf_kopf_leistungsmonat_mm_jjjj(tmp_path):
    a = orm_aufstellung(
        leistung_von=date(2026, 7, 1),
        leistung_bis=date(2026, 7, 31),
        ausstellungsdatum=date(2026, 8, 1),
        anlagen=[
            orm_anlage("abrechnungsbericht"),
            orm_anlage("zahlungsbericht", sha256="b" * 64, groesse=4096),
        ],
    )
    ziel = tmp_path / "aufstellung.pdf"
    erzeuge_pdf(a, _firma(), ziel)
    t = text(ziel)
    assert "Leistungsmonat:" in t
    assert "07/2026" in t
    assert "07.2026" not in t


def test_d9_detail_und_liste_leistungsmonat(client, pg_session):
    a = speichere_aufstellung(
        pg_session,
        leistung_von=date(2026, 7, 1),
        leistung_bis=date(2026, 7, 31),
    )
    detail = client.get(f"/aufstellungen/{a.id}").text
    liste = client.get("/aufstellungen").text
    assert "07/2026" in detail
    assert "07/2026" in liste
    # Nicht auf "07.2026" negativ pruefen: steht als Teil von "01.07.2026".
    assert ">07.2026<" not in detail
    assert ">07.2026<" not in liste


def test_d9_kopftext_leistungsmonat():
    kunde = Customer(
        customer_number="K-1", name="Probe GmbH", address_line1="Weg 1",
        zip_code="10115", city="Berlin", country="DE",
        kopftext="Abrechnung {leistungsmonat}",
    )
    v = entwurfs_vorbelegung(kunde, date(2026, 7, 1), date(2026, 7, 31))
    assert v.kopftext == "Abrechnung 07/2026"


def test_339_2_hoher_betrag_mit_tausenderpunkt():
    """339-2: Die Warnung zum hohen Rechnungsbetrag nennt den Betrag deutsch
    (Tausenderpunkt, Komma), nicht als 12345.67 neben „10.000 €“."""
    from decimal import Decimal

    from app.services.validator import validate_invoice
    from tests.factories import company_stub, customer_stub, validator_invoice_stub

    _, warnings = validate_invoice(
        validator_invoice_stub(
            gross_total=Decimal("12345.67"), customer=customer_stub(vat_id=None),
        ),
        company_stub(),
    )
    texte = [w.message for w in warnings if w.code == "HIGH_VALUE_NO_BUYER_VAT_ID"]
    assert texte, [w.code for w in warnings]
    assert "12.345,67 €" in texte[0], texte[0]
