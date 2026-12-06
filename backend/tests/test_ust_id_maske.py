"""Formular-Baustein ust_id_maske: uebernehmen und meldung_beim_oeffnen (319-2)."""
from datetime import datetime, timezone
from types import SimpleNamespace

from app.services.ust_id_pruefung import pruefe_ust_id_format
from app.services.ust_id_muster import pruefe_ust_id_landesformat

# Konstruierte Probewerte (keine echten Nummern).
GROB_FALSCH = "DE123456789/"
LANDES_FALSCH = "DE12345678"  # lesbar, aber nicht 9 Ziffern
GUELTIG = "DE123456789"
ANDERE_GUELTIG = "DE987654321"


def _eintrag(vat_id=None, *, mit_pruefstand=False):
    e = SimpleNamespace(
        vat_id=vat_id,
        vat_id_checked_at=None,
        vat_id_check_valid=None,
        vat_id_vies_name=None,
        vat_id_name_match=None,
    )
    if mit_pruefstand:
        e.vat_id_checked_at = datetime(2024, 6, 1, tzinfo=timezone.utc)
        e.vat_id_check_valid = True
        e.vat_id_vies_name = "Probe Kunde GmbH"
        e.vat_id_name_match = "stimmt"
    return e


def _snapshot(e):
    return (
        e.vat_id,
        e.vat_id_checked_at,
        e.vat_id_check_valid,
        e.vat_id_vies_name,
        e.vat_id_name_match,
    )


def test_grob_falsch_laesst_eintrag_unveraendert():
    from app.services import ust_id_maske

    e = _eintrag(GUELTIG, mit_pruefstand=True)
    vorher = _snapshot(e)
    assert pruefe_ust_id_format(GROB_FALSCH)
    meldung = ust_id_maske.uebernehmen(e, GROB_FALSCH)
    assert meldung is not None
    assert _snapshot(e) == vorher


def test_leere_eingabe_setzt_zurueck():
    from app.services import ust_id_maske

    e = _eintrag(GUELTIG, mit_pruefstand=True)
    assert ust_id_maske.uebernehmen(e, "   ") is None
    assert e.vat_id is None
    assert e.vat_id_checked_at is None
    assert e.vat_id_check_valid is None
    assert e.vat_id_vies_name is None
    assert e.vat_id_name_match is None


def test_unveraenderte_bestandsnummer_mit_falschem_landesformat_ohne_meldung():
    """#314: unveraenderte Altnummer trotz Landesformat-Verstoss uebernehmen."""
    from app.services import ust_id_maske

    assert pruefe_ust_id_landesformat(LANDES_FALSCH)
    e = _eintrag(LANDES_FALSCH, mit_pruefstand=True)
    vorher = _snapshot(e)
    assert ust_id_maske.uebernehmen(e, LANDES_FALSCH) is None
    assert _snapshot(e) == vorher


def test_geaenderte_nummer_falsches_landesformat_meldet_und_laesst_unveraendert():
    from app.services import ust_id_maske

    e = _eintrag(GUELTIG, mit_pruefstand=True)
    vorher = _snapshot(e)
    meldung = ust_id_maske.uebernehmen(e, LANDES_FALSCH)
    assert meldung is not None
    assert "entspricht nicht dem Format" in meldung
    assert _snapshot(e) == vorher


def test_gueltige_neue_nummer_setzt_pruefstand_zurueck():
    from app.services import ust_id_maske

    e = _eintrag(GUELTIG, mit_pruefstand=True)
    assert ust_id_maske.uebernehmen(e, ANDERE_GUELTIG) is None
    assert e.vat_id == ANDERE_GUELTIG
    assert e.vat_id_checked_at is None
    assert e.vat_id_check_valid is None
    assert e.vat_id_vies_name is None
    assert e.vat_id_name_match is None


def test_meldung_beim_oeffnen_grob_falsch():
    from app.services import ust_id_maske

    grob = pruefe_ust_id_format(GROB_FALSCH)
    assert grob
    assert ust_id_maske.meldung_beim_oeffnen(GROB_FALSCH) == (grob, None)


def test_meldung_beim_oeffnen_nur_landesformat_falsch():
    from app.services import ust_id_maske

    hinweis = pruefe_ust_id_landesformat(LANDES_FALSCH)
    assert hinweis
    assert ust_id_maske.meldung_beim_oeffnen(LANDES_FALSCH) == (None, hinweis)


def test_meldung_beim_oeffnen_gueltig():
    from app.services import ust_id_maske

    assert ust_id_maske.meldung_beim_oeffnen(GUELTIG) == (None, None)


def test_meldung_beim_oeffnen_none():
    from app.services import ust_id_maske

    assert ust_id_maske.meldung_beim_oeffnen(None) == (None, None)
    assert ust_id_maske.meldung_beim_oeffnen("") == (None, None)
