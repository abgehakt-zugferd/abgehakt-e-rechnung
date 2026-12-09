"""
Format der USt-IdNr. je Mitgliedstaat (#314, Teil 2).

Bisher prueft abgehakt nur zwei Buchstaben plus [A-Z0-9]+. Eine Nummer mit
falscher Laenge fiel erst bei VIES auf, und ohne VIES gar nicht.

- Speichern (Kunde, Firma): Fehler nur, wenn sich die normalisierte Nummer
  gegenueber dem gespeicherten Wert aendert. Eine unveraenderte Bestandsnummer
  sperrt die Stammdaten nicht.
- Finalisieren: Musterverstoss bei AE und K ist ein Fehler (Pflichtangabe nach
  § 14a UStG, geht in die Zusammenfassende Meldung), sonst eine Warnung.
- Praefixe ausserhalb der EU (etwa CH) werden nicht geprueft.

Naehte: die Routen (Formular), validate_invoice (Stub, ohne DB).
Alle Nummern sind erfundene Probewerte.
"""
import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app
from app.models.customer import Customer
from app.services.validator import validate_invoice
from tests.factories import (
    company_stub, customer_stub, orm_customer, validator_invoice_stub,
)
from tests.test_vies_speichert_zuerst import _firma, _firmenformular, _kundenformular

HINWEIS = "entspricht nicht dem Format"
LU_ZU_LANG = "LU" + "123456789"
LU_PASST = "LU" + "12345678"


@pytest.fixture
def client(pg_session):
    app.dependency_overrides[get_db] = lambda: pg_session
    with TestClient(app, follow_redirects=False) as c:
        yield c
    app.dependency_overrides.clear()


def _kunde(pg_session, vat_id):
    k = orm_customer(customer_number="K-314", country="LU", vat_id=vat_id)
    pg_session.add(k)
    pg_session.commit()
    pg_session.refresh(k)
    return k


def _lade(pg_session, kunde_id):
    pg_session.expire_all()
    return pg_session.get(Customer, kunde_id)


# --- Speichern: Kunde ---------------------------------------------------------

def test_kunde_neue_nummer_mit_falscher_laenge_wird_abgelehnt(client, pg_session):
    kunde = _kunde(pg_session, LU_PASST)
    r = client.post(
        f"/customers/{kunde.id}/bearbeiten",
        data=_kundenformular(customer_number="K-314", country="LU", vat_id=LU_ZU_LANG),
    )
    assert r.status_code == 400
    assert HINWEIS in r.text
    assert _lade(pg_session, kunde.id).vat_id == LU_PASST


def test_neuer_kunde_mit_falscher_laenge_wird_nicht_angelegt(client, pg_session):
    r = client.post(
        "/customers/neu",
        data=_kundenformular(customer_number="K-314-NEU", country="LU", vat_id=LU_ZU_LANG),
    )
    assert r.status_code == 400
    assert HINWEIS in r.text
    pg_session.expire_all()
    assert pg_session.query(Customer).filter(
        Customer.customer_number == "K-314-NEU").count() == 0


@pytest.mark.parametrize("eingabe", [LU_ZU_LANG, "lu 1234 56789"])
def test_unveraenderte_bestandsnummer_sperrt_die_adressaenderung_nicht(
    client, pg_session, eingabe,
):
    kunde = _kunde(pg_session, LU_ZU_LANG)
    r = client.post(
        f"/customers/{kunde.id}/bearbeiten",
        data=_kundenformular(
            customer_number="K-314", country="LU", vat_id=eingabe,
            address_line1="Geaenderte Strasse 9",
        ),
    )
    assert r.status_code == 303, r.text
    k = _lade(pg_session, kunde.id)
    assert k.address_line1 == "Geaenderte Strasse 9"
    assert k.vat_id == LU_ZU_LANG


def test_bearbeiten_zeigt_hinweis_bei_bestandsnummer(client, pg_session):
    kunde = _kunde(pg_session, LU_ZU_LANG)
    r = client.get(f"/customers/{kunde.id}/bearbeiten")
    assert r.status_code == 200
    assert HINWEIS in r.text


def test_bearbeiten_zeigt_landesformat_nicht_als_fehler(client, pg_session):
    """317-5: Speichern sperrt eine unveraenderte Bestandsnummer nicht, also
    steht der Landesformat-Hinweis nicht im roten Fehlerfeld."""
    from app.services.ust_id_muster import pruefe_ust_id_landesformat
    kunde = _kunde(pg_session, LU_ZU_LANG)
    meldung = pruefe_ust_id_landesformat(LU_ZU_LANG)
    assert meldung
    r = client.get(f"/customers/{kunde.id}/bearbeiten")
    assert r.status_code == 200
    assert f"Hinweis: {meldung}" in r.text
    assert f"✗ {meldung}" not in r.text


def test_bearbeiten_zeigt_unlesbare_bestandsnummer_als_fehler(client, pg_session):
    """319-1: Eine grob unlesbare Altnummer sperrt das Speichern, also bleibt
    die Meldung im roten Fehlerfeld und wird kein gelber Hinweis."""
    from app.services.ust_id_pruefung import pruefe_ust_id_format
    unlesbar = "DE" + "123456789/"
    grob = pruefe_ust_id_format(unlesbar)
    assert grob
    kunde = _kunde(pg_session, unlesbar)
    r = client.get(f"/customers/{kunde.id}/bearbeiten")
    assert r.status_code == 400
    assert f"✗ {grob}" in r.text
    assert "Hinweis: " not in r.text


def test_passende_nummer_wird_gespeichert(client, pg_session):
    kunde = _kunde(pg_session, None)
    r = client.post(
        f"/customers/{kunde.id}/bearbeiten",
        data=_kundenformular(customer_number="K-314", country="LU", vat_id=LU_PASST),
    )
    assert r.status_code == 303, r.text
    assert _lade(pg_session, kunde.id).vat_id == LU_PASST


# --- Speichern: Firma ---------------------------------------------------------

def test_firma_neue_nummer_mit_falscher_laenge_wird_abgelehnt(client, pg_session):
    client.post("/settings/firma", data=_firmenformular())
    r = client.post("/settings/firma", data=_firmenformular(vat_id="DE" + "12345678"))
    assert r.status_code == 400
    assert HINWEIS in r.text
    assert _firma(pg_session).vat_id != "DE" + "12345678"


def test_firma_unveraenderte_bestandsnummer_sperrt_nicht(client, pg_session):
    client.post("/settings/firma", data=_firmenformular())
    f = _firma(pg_session)
    f.vat_id = "DE" + "12345678"
    pg_session.commit()
    r = client.post(
        "/settings/firma",
        data=_firmenformular(vat_id="DE" + "12345678", address_line1="Andere Strasse 2"),
    )
    assert r.status_code == 303, r.text
    assert _firma(pg_session).address_line1 == "Andere Strasse 2"


# --- Finalisieren (validate_invoice) -----------------------------------------

def _befunde(kategorie, vat_id, land="LU"):
    kunde = customer_stub(country=land, vat_id=vat_id)
    inv = validator_invoice_stub(customer=kunde, tax_category=kategorie)
    errors, warnings = validate_invoice(inv, company_stub())
    return {e.code for e in errors}, {w.code for w in warnings}


@pytest.mark.parametrize("kategorie", ["AE", "K"])
def test_ae_und_k_mit_falschem_format_sind_fehler(kategorie):
    errors, _ = _befunde(kategorie, LU_ZU_LANG)
    assert "BUYER_VAT_ID_FORMAT" in errors


def test_andere_kategorie_mit_falschem_format_ist_warnung():
    errors, warnings = _befunde("S", LU_ZU_LANG)
    assert "BUYER_VAT_ID_FORMAT" not in errors
    assert "BUYER_VAT_ID_FORMAT" in warnings


def test_eigene_nummer_mit_falschem_format_warnt():
    inv = validator_invoice_stub(customer=customer_stub())
    _, warnings = validate_invoice(inv, company_stub(vat_id="DE" + "12345678"))
    assert "SELLER_VAT_ID_FORMAT" in {w.code for w in warnings}


@pytest.mark.parametrize("vat_id,land", [
    # je Land ein passender Probewert, nach dem amtlichen Muster gebaut
    ("AT" + "U12345678", "AT"),
    ("BE" + "0123456789", "BE"),
    ("DE" + "123456789", "DE"),
    ("EL" + "123456789", "GR"),
    ("GR" + "123456789", "GR"),
    ("ES" + "A1234567B", "ES"),
    ("FR" + "AB123456789", "FR"),
    ("IE" + "1234567AB", "IE"),
    ("IT" + "12345678901", "IT"),
    ("NL" + "123456789B01", "NL"),
    ("SE" + "123456789012", "SE"),
    ("XI" + "123456789", "GB"),
    ("CHE" + "123456789MWST", "CH"),
])
def test_passende_formate_ergeben_keinen_befund(vat_id, land):
    errors, warnings = _befunde("K", vat_id, land)
    assert "BUYER_VAT_ID_FORMAT" not in errors | warnings


@pytest.mark.parametrize("vat_id", [
    "AT" + "12345678",        # U fehlt
    "BE" + "123456789",       # neun statt zehn Ziffern
    "DE" + "1234567890",      # zehn statt neun
    "NL" + "123456789A01",    # B fehlt
    "IT" + "1234567890",      # zehn statt elf
    "FR" + "AB12345678",      # acht statt neun Ziffern
])
def test_falsche_formate_werden_erkannt(vat_id):
    errors, _ = _befunde("K", vat_id, vat_id[:2])
    assert "BUYER_VAT_ID_FORMAT" in errors
