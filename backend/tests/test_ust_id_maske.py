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


def _vies_eintrag(vat_id=None, name="Probe Kunde GmbH"):
    e = _eintrag(vat_id)
    e.name = name
    return e


def _vies_ergebnis(**over):
    from app.services.ust_id_pruefung import UstIdPruefungErgebnis

    werte = dict(
        verfuegbar=True,
        gueltig=True,
        registrierter_name="Probe Kunde GmbH",
        registrierte_adresse=None,
        name_abgleich="stimmt",
        fehlercode=None,
        geprueft_am=datetime(2024, 7, 1, tzinfo=timezone.utc),
    )
    werte.update(over)
    return UstIdPruefungErgebnis(**werte)


def test_vies_pruefen_ohne_vat_id_meldet_ohne_abfrage():
    from app.services import ust_id_maske

    e = _vies_eintrag(None)
    vorher = _snapshot(e)
    aufgerufen = []

    def abfrage(*a, **k):
        aufgerufen.append((a, k))
        raise AssertionError("abfrage darf ohne vat_id nicht laufen")

    meldung = ust_id_maske.vies_pruefen(e, "DE987654321", abfrage=abfrage)
    assert meldung == "Keine USt-IdNr. zum Pruefen."
    assert aufgerufen == []
    assert _snapshot(e) == vorher


def test_vies_pruefen_mit_vat_id_ruft_abfrage_und_speichert():
    from app.services import ust_id_maske

    e = _vies_eintrag(GUELTIG)
    ergebnis = _vies_ergebnis()
    empfangen = []

    def abfrage(vat_id, name, anfrager):
        empfangen.append((vat_id, name, anfrager))
        return ergebnis

    assert ust_id_maske.vies_pruefen(e, "DE987654321", abfrage=abfrage) is None
    assert empfangen == [(GUELTIG, "Probe Kunde GmbH", "DE987654321")]
    assert e.vat_id_checked_at == ergebnis.geprueft_am
    assert e.vat_id_check_valid is True
    assert e.vat_id_vies_name == "Probe Kunde GmbH"
    assert e.vat_id_name_match == "stimmt"
