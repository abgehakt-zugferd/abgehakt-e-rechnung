"""Nacharbeit PR #317 / Issue #314 Teil 2: Entwurf, eigene Nummer, volle Muster.

Alle Nummern sind erfundene Probewerte (aufsteigende Ziffern, zerlegte Literale).
"""
import pytest

from app.services.steuerkategorie_land import EU_MITGLIEDSTAATEN
from app.services.ust_id_muster import UST_ID_MUSTER, pruefe_ust_id_landesformat
from app.services.validator import validate_invoice
from tests.factories import company_stub, customer_stub, validator_invoice_stub

LU_ZU_LANG = "LU" + "123456789"
LU_PASST = "LU" + "12345678"
DE_ZU_KURZ = "DE" + "12345678"

# Je Musterschluessel: passend, dann Negativ (eine Ziffer laenger bzw. ueber Obergrenze).
_PROBEWERTE = [
    ("AT", "AT" + "U12345678", "AT" + "U123456789"),
    ("BE", "BE" + "0123456789", "BE" + "01234567890"),
    ("BG", "BG" + "123456789", "BG" + "12345678901"),       # Obergrenze 10
    ("CY", "CY" + "12345678A", "CY" + "12345678A1"),
    ("CZ", "CZ" + "12345678", "CZ" + "12345678901"),         # Obergrenze 10
    ("DE", "DE" + "123456789", "DE" + "1234567890"),
    ("DK", "DK" + "12345678", "DK" + "123456789"),
    ("EE", "EE" + "123456789", "EE" + "1234567890"),
    ("EL", "EL" + "123456789", "EL" + "1234567890"),
    ("ES", "ES" + "A1234567B", "ES" + "A1234567B1"),
    ("FI", "FI" + "12345678", "FI" + "123456789"),
    ("FR", "FR" + "AB123456789", "FR" + "AB1234567890"),
    ("HR", "HR" + "12345678901", "HR" + "123456789012"),
    ("HU", "HU" + "12345678", "HU" + "123456789"),
    ("IE", "IE" + "1234567A", "IE" + "1234567A1"),
    ("IT", "IT" + "12345678901", "IT" + "123456789012"),
    ("LT", "LT" + "123456789", "LT" + "1234567890123"),      # Obergrenze 12
    ("LU", "LU" + "12345678", "LU" + "123456789"),
    ("LV", "LV" + "12345678901", "LV" + "123456789012"),
    ("MT", "MT" + "12345678", "MT" + "123456789"),
    ("NL", "NL" + "123456789B01", "NL" + "123456789B012"),
    ("PL", "PL" + "1234567890", "PL" + "12345678901"),
    ("PT", "PT" + "123456789", "PT" + "1234567890"),
    ("RO", "RO" + "12", "RO" + "12345678901"),               # Obergrenze 10
    ("SE", "SE" + "123456789012", "SE" + "1234567890123"),
    ("SI", "SI" + "12345678", "SI" + "123456789"),
    ("SK", "SK" + "1234567890", "SK" + "12345678901"),
    ("XI", "XI" + "123456789", "XI" + "1234567890123"),      # Obergrenze 12
]


def _befunde(kategorie, vat_id, land="LU", *, status="draft", company=None):
    """Wie test_ust_id_landesformat._befunde, zusaetzlich status und Firma."""
    kunde = customer_stub(country=land, vat_id=vat_id)
    inv = validator_invoice_stub(
        customer=kunde, tax_category=kategorie, status=status,
    )
    errors, warnings = validate_invoice(inv, company or company_stub())
    return {e.code for e in errors}, {w.code for w in warnings}


def test_musterschluessel_sind_eu_mit_el_statt_gr_plus_xi():
    erwartet = (EU_MITGLIEDSTAATEN - {"GR"}) | {"EL", "XI"}
    assert set(UST_ID_MUSTER) == erwartet


@pytest.mark.parametrize("land,ok,_bad", _PROBEWERTE)
def test_passender_probewert_ohne_befund(land, ok, _bad):
    assert land in UST_ID_MUSTER
    assert pruefe_ust_id_landesformat(ok) is None


@pytest.mark.parametrize("land,_ok,bad", _PROBEWERTE)
def test_negativwert_ergibt_befund(land, _ok, bad):
    assert pruefe_ust_id_landesformat(bad) is not None


def test_alle_achtundzwanzig_muster_haben_probewerte():
    assert {land for land, _, _ in _PROBEWERTE} == set(UST_ID_MUSTER)


@pytest.mark.parametrize("kategorie", ["AE", "K"])
def test_entwurf_ae_k_falsches_kaeuferformat_ist_fehler(kategorie):
    errors, warnings = _befunde(kategorie, LU_ZU_LANG, status="draft")
    assert "BUYER_VAT_ID_FORMAT" in errors
    assert "BUYER_VAT_ID_FORMAT" not in warnings


@pytest.mark.parametrize("kategorie", ["AE", "K"])
def test_gestellter_ae_k_falsches_kaeuferformat_ist_warnung(kategorie):
    errors, warnings = _befunde(kategorie, LU_ZU_LANG, status="issued")
    assert "BUYER_VAT_ID_FORMAT" not in errors
    assert "BUYER_VAT_ID_FORMAT" in warnings


@pytest.mark.parametrize("kategorie", ["AE", "K"])
def test_entwurf_ae_k_falsches_verkaeuferformat_ist_fehler(kategorie):
    errors, warnings = _befunde(
        kategorie, LU_PASST, status="draft",
        company=company_stub(vat_id=DE_ZU_KURZ),
    )
    assert "SELLER_VAT_ID_FORMAT" in errors
    assert "SELLER_VAT_ID_FORMAT" not in warnings


@pytest.mark.parametrize("kategorie", ["AE", "K"])
def test_gestellter_ae_k_falsches_verkaeuferformat_ist_warnung(kategorie):
    errors, warnings = _befunde(
        kategorie, LU_PASST, status="issued",
        company=company_stub(vat_id=DE_ZU_KURZ),
    )
    assert "SELLER_VAT_ID_FORMAT" not in errors
    assert "SELLER_VAT_ID_FORMAT" in warnings


# 317-8: Bei Spannenmustern auch die Obergrenze als passend pruefen,
# sonst bliebe eine Verengung (z. B. BG auf genau 9) gruen.
_OBERGRENZEN = [
    "BG" + "1234567890",
    "CZ" + "1234567890",
    "LT" + "123456789012",
    "RO" + "1234567890",
    "XI" + "123456789012",
    "XI" + "GD123",
    "XI" + "HA123",
]


@pytest.mark.parametrize("ust_id", _OBERGRENZEN)
def test_obergrenze_der_spanne_ohne_befund(ust_id):
    assert pruefe_ust_id_landesformat(ust_id) is None


# 317-7: Unlesbare Zeichen hinter dem Praefix (Altbestand vor 3a7135c) duerfen
# den Formatbefund nicht verlieren; der Pruefweg ruft die Grobpruefung nicht auf.
DE_MIT_SONDERZEICHEN = "DE" + "123456789/"


@pytest.mark.parametrize(
    "ust_id", [DE_MIT_SONDERZEICHEN, "IE" + "1+23456A", "DE" + "12345678Ü"],
)
def test_unlesbare_eu_nummer_ergibt_formatbefund(ust_id):
    assert pruefe_ust_id_landesformat(ust_id) is not None


def test_leere_eingabe_ohne_formatbefund():
    assert pruefe_ust_id_landesformat("") is None
    assert pruefe_ust_id_landesformat(None) is None


def test_entwurf_ae_unlesbare_kaeufernummer_ist_fehler():
    errors, warnings = _befunde("AE", DE_MIT_SONDERZEICHEN, status="draft")
    assert "BUYER_VAT_ID_FORMAT" in errors


def test_gestellter_ae_unlesbare_kaeufernummer_ist_warnung():
    errors, warnings = _befunde("AE", DE_MIT_SONDERZEICHEN, status="issued")
    assert "BUYER_VAT_ID_FORMAT" not in errors
    assert "BUYER_VAT_ID_FORMAT" in warnings
