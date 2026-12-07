"""Kundenmaske: Eingaben behalten, alle Fehler auf einmal, Speichern-Bestaetigung (323-1a).

Naht: GET/POST /customers/neu und /customers/{id}/bearbeiten (TestClient, pg_session).
Messung am HTML (value/selected/textarea, aria-describedby, Sprunglinks), nicht an
Kontextvariablen. Bei Fehler: Kunde unmodifiziert und DB unveraendert.
"""
from __future__ import annotations

from tests.factories import orm_customer
from tests.helpers.kundenmaske_html import (
    assert_eingaben_im_html,
    assert_feldfehler,
    assert_kunde_unveraendert,
    input_value,
    selected,
    snapshot_kunde,
    tag_mit_id,
    textarea,
)
from tests.probe_daten import (
    IBAN_PROBE,
    STEUER_PROBE_ZEHN,
    UST_DE_PROBE,
    UST_DE_PROBE_2,
    UST_DE_PROBE_3,
)

NAME_ALT = "Probe Bestand GmbH"
UST_FALSCH = "DE" + "12345678"
IBAN_FALSCH = "DE00PROBE0000000000000"
HINWEIS_UST = "entspricht nicht dem Format"
HINWEIS_LAND = "Bitte ein Land wählen"
HINWEIS_IBAN = "IBAN-Pruefziffer ist ungueltig"
ANFRAGER_ZEILE = "Eigene USt-IdNr. als Anfragender"
FIRMA_UST = "DE123456789"
# Die ganze Zeile samt Nummer: die Kunden-USt im Test ist dieselbe Nummer,
# FIRMA_UST allein stuende also auch ohne Dialogzeile im HTML.
_ANFRAGER_MIT_NUMMER = f'{ANFRAGER_ZEILE}: <span class="font-mono">{FIRMA_UST}</span>'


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


def test_bearbeiten_iban_fehler_behaelt_alle_anderen_eingaben(client, pg_session):
    kunde = _kunde(pg_session)
    snap = snapshot_kunde(kunde)
    daten = _volle_eingabe(bank_iban=IBAN_FALSCH)
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    assert HINWEIS_IBAN in r.text
    assert_eingaben_im_html(r.text, daten, ohne={"bank_iban"})
    assert input_value(r.text, "bank_iban") == IBAN_FALSCH
    assert_kunde_unveraendert(pg_session, kunde, snap)


def test_bearbeiten_land_fehler_behaelt_alle_anderen_eingaben(client, pg_session):
    kunde = _kunde(pg_session)
    snap = snapshot_kunde(kunde)
    daten = _volle_eingabe(country="   ")
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    assert HINWEIS_LAND in r.text
    assert_eingaben_im_html(r.text, daten, ohne={"country"})
    assert_kunde_unveraendert(pg_session, kunde, snap)


def test_bearbeiten_ust_fehler_behaelt_alle_anderen_eingaben(client, pg_session):
    kunde = _kunde(pg_session)
    snap = snapshot_kunde(kunde)
    daten = _volle_eingabe(vat_id=UST_FALSCH)
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    assert HINWEIS_UST in r.text
    assert_eingaben_im_html(r.text, daten, ohne={"vat_id"})
    assert input_value(r.text, "vat_id") == UST_FALSCH
    assert_kunde_unveraendert(pg_session, kunde, snap)


def test_bearbeiten_kundennummer_vergeben_behaelt_alle_anderen_eingaben(
    client, pg_session,
):
    belegt = _kunde(pg_session, customer_number="K-323-BELEGT", name="Belegt GmbH")
    kunde = _kunde(pg_session, customer_number="K-323-B")
    snap = snapshot_kunde(kunde)
    daten = _volle_eingabe(customer_number=belegt.customer_number)
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    assert f"Kundennummer bereits vergeben: {belegt.customer_number}" in r.text
    assert_eingaben_im_html(r.text, daten, ohne={"customer_number"})
    assert input_value(r.text, "customer_number") == belegt.customer_number
    assert_kunde_unveraendert(pg_session, kunde, snap)


def test_bearbeiten_zwei_fehler_beide_am_feld_mit_sprunglinks(client, pg_session):
    kunde = _kunde(pg_session)
    snap = snapshot_kunde(kunde)
    daten = _volle_eingabe(bank_iban=IBAN_FALSCH, vat_id=UST_FALSCH)
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    assert_feldfehler(r.text, "bank_iban", HINWEIS_IBAN)
    assert_feldfehler(r.text, "vat_id", HINWEIS_UST)
    assert_eingaben_im_html(r.text, daten, ohne={"bank_iban", "vat_id"})
    assert input_value(r.text, "bank_iban") == IBAN_FALSCH
    assert input_value(r.text, "vat_id") == UST_FALSCH
    assert_kunde_unveraendert(pg_session, kunde, snap)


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
    assert_feldfehler(r.text, "bank_iban", HINWEIS_IBAN)
    assert_feldfehler(r.text, "vat_id", HINWEIS_UST)
    assert_eingaben_im_html(r.text, daten, ohne={"bank_iban", "vat_id"})
    assert input_value(r.text, "bank_iban") == IBAN_FALSCH
    assert input_value(r.text, "vat_id") == UST_FALSCH
    pg_session.expire_all()
    from app.models.customer import Customer
    assert pg_session.query(Customer).filter(
        Customer.customer_number == "K-323-ANLAGE",
    ).count() == 0


def test_get_bearbeiten_zeigt_gespeicherte_werte(client, pg_session):
    kunde = _kunde(pg_session)
    r = client.get(f"/customers/{kunde.id}/bearbeiten")
    assert r.status_code == 200
    assert input_value(r.text, "name") == NAME_ALT
    assert input_value(r.text, "customer_number") == "K-323-A"
    assert input_value(r.text, "vat_id") == UST_DE_PROBE
    assert input_value(r.text, "bank_iban") == IBAN_PROBE
    assert selected(r.text, "country") == "DE"
    assert selected(r.text, "belegsprache_vorgabe") == "de"
    assert textarea(r.text, "kopftext") == "Altkopf"
    assert textarea(r.text, "notes") == "Altnotiz"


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


def test_get_und_post_fehler_zeigen_vies_anfragerzeile(client, pg_session):
    """325-1: Firmen-USt-IdNr. im VIES-Dialog auch nach POST-Fehler.

    Firma (conftest DE123456789), Bestand (PROBE_3) und Eingabe (PROBE_2)
    unterscheiden sich: nur so faellt auf, wenn der Anfrager aus dem Kunden kaeme."""
    kunde = _kunde(pg_session, vat_id=UST_DE_PROBE_3)
    get = client.get(f"/customers/{kunde.id}/bearbeiten")
    assert get.status_code == 200
    assert _ANFRAGER_MIT_NUMMER in get.text

    daten = _volle_eingabe(bank_iban=IBAN_FALSCH)
    post = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert post.status_code == 200
    assert HINWEIS_IBAN in post.text
    assert _ANFRAGER_MIT_NUMMER in post.text


def test_zwei_select_fehler_am_jeweiligen_feld_autofokus_erster(client, pg_session):
    """325-6: Select-Fehler am Element; Autofokus auf erstes in Formularreihenfolge."""
    kunde = _kunde(pg_session)
    daten = _volle_eingabe(auftrag_steuer="XX", belegsprache_vorgabe="fr")
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    assert_feldfehler(r.text, "auftrag_steuer", "Unbekannte Steuervorgabe: XX")
    assert_feldfehler(
        r.text, "belegsprache_vorgabe", "Unbekannte Belegsprachenvorgabe: fr",
    )
    assert "autofocus" in tag_mit_id(r.text, "auftrag_steuer")
    assert "autofocus" not in tag_mit_id(r.text, "belegsprache_vorgabe")


def test_integrity_error_kundennummer_als_feldfehler_eingaben_stehen(
    client, pg_session, monkeypatch,
):
    """325-3: Wettlauf um die Nummer markiert customer_number, Eingaben bleiben."""
    belegt = _kunde(pg_session, customer_number="K-323-RACE", name="Belegt GmbH")
    kunde = _kunde(pg_session, customer_number="K-323-C")
    monkeypatch.setattr(
        "app.routers.customers._number_taken", lambda *a, **k: False,
    )
    daten = _volle_eingabe(customer_number=belegt.customer_number)
    r = client.post(f"/customers/{kunde.id}/bearbeiten", data=daten)
    assert r.status_code == 200
    meldung = f"Kundennummer bereits vergeben: {belegt.customer_number}"
    assert_feldfehler(r.text, "customer_number", meldung)
    assert_eingaben_im_html(r.text, daten, ohne={"customer_number"})
    assert input_value(r.text, "customer_number") == belegt.customer_number
