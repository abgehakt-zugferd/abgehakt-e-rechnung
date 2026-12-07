"""Formular-Behandlung der USt-IdNr.: Uebernahme und Anzeigehinweise."""
from __future__ import annotations

from app.services.ust_id_muster import pruefe_ust_id_landesformat
from app.services.ust_id_pruefung import (
    normalisiere_ust_id,
    pruefe_ust_id_format,
    pruefe_ust_id_vies,
    speichern,
    zuruecksetzen,
)


def _normalisiert(roh: str | None) -> str | None:
    """Die eine Lesart der Eingabe fuer pruefen und uebernehmen; leer heisst None."""
    return normalisiere_ust_id(roh) if (roh or "").strip() else None


def _geaendert(eintrag, neu: str | None) -> bool:
    return neu != eintrag.vat_id


def pruefen(eintrag, roh: str | None) -> str | None:
    """Nebenwirkungsfreie Pruefung. Fehlermeldung oder None."""
    neu = _normalisiert(roh)
    if not neu:
        return None
    fmt = pruefe_ust_id_format(neu)
    if fmt:
        return fmt
    # Landesformat nur bei Aenderung: sonst blockiert eine alte, falsch
    # geschriebene Bestandsnummer jede reine Adressaenderung (#314).
    if _geaendert(eintrag, neu):
        return pruefe_ust_id_landesformat(neu)
    return None


def uebernehmen(eintrag, roh: str | None) -> str | None:
    """Fehlermeldung oder None. Bei Fehler bleibt `eintrag` unveraendert."""
    meldung = pruefen(eintrag, roh)
    if meldung:
        return meldung
    neu = _normalisiert(roh)
    if not neu:
        zuruecksetzen(eintrag)
        eintrag.vat_id = None
        return None
    if _geaendert(eintrag, neu):
        zuruecksetzen(eintrag)
    eintrag.vat_id = neu
    return None


def meldung_beim_oeffnen(vat_id: str | None) -> tuple[str | None, str | None]:
    """(fehler, hinweis) fuer die Anzeige eines gespeicherten Eintrags."""
    if not vat_id:
        return None, None
    # Speichern sperrt grobe Formatfehler, unverändertes Landesformat nur Hinweis (#317).
    grob = pruefe_ust_id_format(vat_id)
    if grob:
        return grob, None
    return None, pruefe_ust_id_landesformat(vat_id)


def vies_pruefen(eintrag, anfrager_ust_id: str | None = None, abfrage=None) -> str | None:
    """VIES-Abfrage fuer einen gespeicherten Eintrag. Meldung oder None.
    Speichert das Ergebnis am Eintrag; committet nicht."""
    if not eintrag.vat_id:
        return "Keine USt-IdNr. zum Pruefen."
    abfrage = abfrage or pruefe_ust_id_vies
    ergebnis = abfrage(eintrag.vat_id, eintrag.name, anfrager_ust_id)
    speichern(eintrag, ergebnis)
    return None
