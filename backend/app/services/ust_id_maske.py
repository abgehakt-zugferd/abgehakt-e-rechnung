"""Formular-Behandlung der USt-IdNr.: Uebernahme und Anzeigehinweise."""
from __future__ import annotations

from app.services.ust_id_muster import pruefe_ust_id_landesformat
from app.services.ust_id_pruefung import (
    normalisiere_ust_id,
    pruefe_ust_id_format,
    zuruecksetzen,
)


def uebernehmen(eintrag, roh: str | None) -> str | None:
    """Fehlermeldung oder None. Bei Fehler bleibt `eintrag` unveraendert."""
    neu = normalisiere_ust_id(roh) if (roh or "").strip() else None
    if neu:
        fmt = pruefe_ust_id_format(neu)
        if fmt:
            return fmt
    alt = eintrag.vat_id
    if not neu:
        zuruecksetzen(eintrag)
        eintrag.vat_id = None
        return None
    # Landesformat nur bei Aenderung: sonst blockiert eine alte, falsch
    # geschriebene Bestandsnummer jede reine Adressaenderung (#314).
    if neu != alt:
        landes = pruefe_ust_id_landesformat(neu)
        if landes:
            return landes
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
