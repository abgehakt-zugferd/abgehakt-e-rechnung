"""Kundenmaske: Eingaben behalten, alle Fehler auf einmal, Speichern-Bestaetigung (323-1a).

Naht: GET/POST /customers/neu und /customers/{id}/bearbeiten (TestClient, pg_session).
Messung am HTML (value/selected/textarea, aria-describedby, Sprunglinks), nicht an
Kontextvariablen. Bei Fehler: Kunde unmodifiziert und DB unveraendert.
"""
from __future__ import annotations

import re

from tests.factories import orm_customer
from tests.probe_daten import (
    IBAN_PROBE,
    STEUER_PROBE_ZEHN,
    UST_DE_PROBE,
    UST_DE_PROBE_2,
)

NAME_ALT = "Probe Bestand GmbH"
UST_FALSCH = "DE" + "12345678"
IBAN_FALSCH = "DE00PROBE0000000000000"
HINWEIS_UST = "entspricht nicht dem Format"
HINWEIS_LAND = "Bitte ein Land wählen"
HINWEIS_IBAN = "IBAN-Pruefziffer ist ungueltig"


def _kunde(pg_session, **over):
    kw = dict(
        customer_number="K-323-A",
        name=NAME_ALT,
        address_line1="Altweg 1",
        address_line2="Altzusatz",
        zip_code="10115",
        city="Berlin",
        country="DE",
        vat_id=UST_DE_PROBE,
        tax_number=STEUER_PROBE_ZEHN,
        email="alt@probe.test",
        phone="030111",
        cc_emails="cc-alt@probe.test",
        notes="Altnotiz",
        bank_iban=IBAN_PROBE,
        bank_bic="COBADEFFXXX",
        bank_name="Altbank",
        auftrag_steuer="AE",
        kopftext="Altkopf",
        fusstext="Altfuss",
        zahlungshinweis="Altzahlung",
        belegsprache_vorgabe="de",
        is_active=True,
    )
    kw.update(over)
    k = orm_customer(**kw)
    pg_session.add(k)
    pg_session.commit()
    pg_session.refresh(k)
    return k


def _volle_eingabe(**over):
    """Alle Formularfelder geaendert gegen den Bestand; optional ein Fehlerwert."""
    daten = {
        "customer_number": "K-323-NEU",
        "name": "Probe Neu GmbH",
        "address_line1": "Neustrasse 9",
        "address_line2": "Hinterhaus",
        "zip_code": "80331",
        "city": "Muenchen",
        "country": "AT",
        "vat_id": UST_DE_PROBE_2,
        "tax_number": "23/456/78901",
        "ust_status": "ungeklaert",
        "email": "neu@probe.test",
        "phone": "089999",
        "cc_emails": "cc-neu@probe.test",
        "notes": "Neunotiz mit Inhalt",
        "bank_iban": IBAN_PROBE,
        "bank_bic": "BYLADEM1001",
        "bank_name": "Neubank",
        "auftrag_steuer": "",
        "kopftext": "Neuer Kopf",
        "fusstext": "Neuer Fuss",
        "zahlungshinweis": "Neue Zahlung",
        "belegsprache_vorgabe": "en",
        "is_active": "0",
    }
    daten.update(over)
    return daten


def _input_value(html: str, name: str) -> str:
    for m in re.finditer(r"<input\b[^>]*>", html, re.I):
        tag = m.group(0)
        if re.search(rf'\bname="{re.escape(name)}"', tag):
            wert = re.search(r'\bvalue="([^"]*)"', tag)
            return wert.group(1) if wert else ""
    raise AssertionError(f"input name={name} fehlt")


def _textarea(html: str, name: str) -> str:
    m = re.search(
        rf'<textarea\b[^>]*name="{re.escape(name)}"[^>]*>(.*?)</textarea>',
        html,
        re.I | re.S,
    )
    assert m, f"textarea name={name} fehlt"
    return m.group(1)


def _selected(html: str, name: str) -> str:
    m = re.search(
        rf'<select\b[^>]*name="{re.escape(name)}"[^>]*>(.*?)</select>',
        html,
        re.I | re.S,
    )
    assert m, f"select name={name} fehlt"
    block = m.group(1)
    for opt in re.finditer(r"<option\b([^>]*)>", block, re.I):
        attrs = opt.group(1)
        if re.search(r"\bselected\b", attrs):
            wert = re.search(r'\bvalue="([^"]*)"', attrs)
            assert wert, f"selected option ohne value in {name}"
            return wert.group(1)
    raise AssertionError(f"keine selected option in {name}")


def _assert_eingaben_im_html(html: str, daten: dict, *, ohne: set[str]):
    """Jedes geaenderte Feld ausser den fehlerhaften traegt den eingegebenen Wert."""
    text_felder = (
        "customer_number", "name", "address_line1", "address_line2",
        "zip_code", "city", "vat_id", "tax_number", "email", "phone",
        "cc_emails", "bank_iban", "bank_bic", "bank_name",
    )
    for feld in text_felder:
        if feld in ohne:
            continue
        assert _input_value(html, feld) == daten[feld], feld
    for feld in ("notes", "kopftext", "fusstext", "zahlungshinweis"):
        if feld in ohne:
            continue
        assert _textarea(html, feld) == daten[feld], feld
    for feld in ("country", "auftrag_steuer", "belegsprache_vorgabe", "is_active"):
        if feld in ohne:
            continue
        assert _selected(html, feld) == daten[feld], feld


def _assert_kunde_unveraendert(pg_session, kunde, snap: dict):
    assert not pg_session.is_modified(kunde)
    assert kunde not in pg_session.dirty
    for feld, wert in snap.items():
        assert getattr(kunde, feld) == wert, feld


def _snapshot(kunde) -> dict:
    return {
        "customer_number": kunde.customer_number,
        "name": kunde.name,
        "address_line1": kunde.address_line1,
        "address_line2": kunde.address_line2,
        "zip_code": kunde.zip_code,
        "city": kunde.city,
        "country": kunde.country,
        "vat_id": kunde.vat_id,
        "tax_number": kunde.tax_number,
        "email": kunde.email,
        "phone": kunde.phone,
        "cc_emails": kunde.cc_emails,
        "notes": kunde.notes,
        "bank_iban": kunde.bank_iban,
        "bank_bic": kunde.bank_bic,
        "bank_name": kunde.bank_name,
        "auftrag_steuer": kunde.auftrag_steuer,
        "kopftext": kunde.kopftext,
        "fusstext": kunde.fusstext,
        "zahlungshinweis": kunde.zahlungshinweis,
        "belegsprache_vorgabe": kunde.belegsprache_vorgabe,
        "is_active": kunde.is_active,
    }


def _assert_feldfehler(html: str, feld: str, meldung: str):
    assert f'id="{feld}"' in html
    assert f'aria-invalid="true"' in html
    assert f'aria-describedby="{feld}-fehler"' in html
    m = re.search(
        rf'id="{re.escape(feld)}-fehler"[^>]*>(.*?)</',
        html,
        re.I | re.S,
    )
    assert m, f"Fehlerlement {feld}-fehler fehlt"
    assert meldung in m.group(1)
    assert 'role="alert"' in html
    assert f'href="#{feld}"' in html


def test_bearbeiten_iban_fehler_behaelt_alle_anderen_eingaben(client, pg_session):
    kunde = _kunde(pg_session)
    snap = _snapshot(kunde)
    daten = _volle_eingabe(bank_iban=IBAN_FALSCH)
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    assert HINWEIS_IBAN in r.text
    _assert_eingaben_im_html(r.text, daten, ohne={"bank_iban"})
    assert _input_value(r.text, "bank_iban") == IBAN_FALSCH
    _assert_kunde_unveraendert(pg_session, kunde, snap)


def test_bearbeiten_land_fehler_behaelt_alle_anderen_eingaben(client, pg_session):
    kunde = _kunde(pg_session)
    snap = _snapshot(kunde)
    daten = _volle_eingabe(country="   ")
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    assert HINWEIS_LAND in r.text
    _assert_eingaben_im_html(r.text, daten, ohne={"country"})
    _assert_kunde_unveraendert(pg_session, kunde, snap)


def test_bearbeiten_ust_fehler_behaelt_alle_anderen_eingaben(client, pg_session):
    kunde = _kunde(pg_session)
    snap = _snapshot(kunde)
    daten = _volle_eingabe(vat_id=UST_FALSCH)
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    assert HINWEIS_UST in r.text
    _assert_eingaben_im_html(r.text, daten, ohne={"vat_id"})
    assert _input_value(r.text, "vat_id") == UST_FALSCH
    _assert_kunde_unveraendert(pg_session, kunde, snap)


def test_bearbeiten_kundennummer_vergeben_behaelt_alle_anderen_eingaben(
    client, pg_session,
):
    belegt = _kunde(pg_session, customer_number="K-323-BELEGT", name="Belegt GmbH")
    kunde = _kunde(pg_session, customer_number="K-323-B")
    snap = _snapshot(kunde)
    daten = _volle_eingabe(customer_number=belegt.customer_number)
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    assert f"Kundennummer bereits vergeben: {belegt.customer_number}" in r.text
    _assert_eingaben_im_html(r.text, daten, ohne={"customer_number"})
    assert _input_value(r.text, "customer_number") == belegt.customer_number
    _assert_kunde_unveraendert(pg_session, kunde, snap)


def test_bearbeiten_zwei_fehler_beide_am_feld_mit_sprunglinks(client, pg_session):
    kunde = _kunde(pg_session)
    snap = _snapshot(kunde)
    daten = _volle_eingabe(bank_iban=IBAN_FALSCH, vat_id=UST_FALSCH)
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    _assert_feldfehler(r.text, "bank_iban", HINWEIS_IBAN)
    _assert_feldfehler(r.text, "vat_id", HINWEIS_UST)
    _assert_eingaben_im_html(r.text, daten, ohne={"bank_iban", "vat_id"})
    assert _input_value(r.text, "bank_iban") == IBAN_FALSCH
    assert _input_value(r.text, "vat_id") == UST_FALSCH
    _assert_kunde_unveraendert(pg_session, kunde, snap)


def test_anlegen_zwei_fehler_beide_meldungen_eingaben_stehen_kein_kunde(
    client, pg_session,
):
    daten = _volle_eingabe(
        customer_number="K-323-ANLAGE",
        bank_iban=IBAN_FALSCH,
        vat_id=UST_FALSCH,
        is_active="1",
    )
    r = client.post("/customers/neu", data=daten)
    assert r.status_code == 200
    _assert_feldfehler(r.text, "bank_iban", HINWEIS_IBAN)
    _assert_feldfehler(r.text, "vat_id", HINWEIS_UST)
    _assert_eingaben_im_html(r.text, daten, ohne={"bank_iban", "vat_id"})
    assert _input_value(r.text, "bank_iban") == IBAN_FALSCH
    assert _input_value(r.text, "vat_id") == UST_FALSCH
    pg_session.expire_all()
    from app.models.customer import Customer
    assert pg_session.query(Customer).filter(
        Customer.customer_number == "K-323-ANLAGE",
    ).count() == 0


def test_get_bearbeiten_zeigt_gespeicherte_werte(client, pg_session):
    kunde = _kunde(pg_session)
    r = client.get(f"/customers/{kunde.id}/bearbeiten")
    assert r.status_code == 200
    assert _input_value(r.text, "name") == NAME_ALT
    assert _input_value(r.text, "customer_number") == "K-323-A"
    assert _input_value(r.text, "vat_id") == UST_DE_PROBE
    assert _input_value(r.text, "bank_iban") == IBAN_PROBE
    assert _selected(r.text, "country") == "DE"
    assert _selected(r.text, "belegsprache_vorgabe") == "de"
    assert _textarea(r.text, "kopftext") == "Altkopf"
    assert _textarea(r.text, "notes") == "Altnotiz"


def test_erfolgreiches_speichern_redirect_und_gespeichert(client, pg_session):
    kunde = _kunde(pg_session)
    daten = _volle_eingabe()
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 303
    ziel = r.headers["location"]
    assert ziel.startswith("/customers")
    assert "gespeichert" in ziel.lower()
    liste = client.get(ziel)
    if liste.status_code in (301, 302, 303, 307, 308):
        liste = client.get(liste.headers["location"])
    assert liste.status_code == 200
    assert "Gespeichert" in liste.text
    pg_session.expire_all()
    from app.models.customer import Customer
    geladen = pg_session.query(Customer).filter(Customer.id == kunde.id).one()
    assert geladen.name == "Probe Neu GmbH"
    assert geladen.city == "Muenchen"
    assert geladen.country == "AT"
    assert geladen.vat_id == UST_DE_PROBE_2
