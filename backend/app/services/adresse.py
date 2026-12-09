"""Hilfen fuer Adresszeilen auf Belegen und in der XML."""
from __future__ import annotations

from app.laender import normalisiere_land


def bereinige_adresszeile2(name: str | None, line2: str | None) -> str | None:
    """Adresszeile 2 nur wenn gesetzt und nicht identisch mit dem Namen.

    In der Praxis wird der Firmenname manchmal versehentlich in Zeile 2
    wiederholt (Setup/Einstellungen). Das erzeugt im PDF-Header und in der
    CII-XML einen sichtbaren Doppelnamen.
    """
    if not line2:
        return None
    line2 = line2.strip()
    if not line2:
        return None
    if name and line2.casefold() == name.strip().casefold():
        return None
    return line2


ANSCHRIFT_PFLICHTFELDER = ("name", "address_line1", "zip_code", "city")
ANSCHRIFT_PFLICHT = "Pflichtangabe auf Rechnungen, bitte ausfüllen."


def anschrift_pruefen(werte: dict) -> dict[str, str]:
    """Feldfehler fuer leere Anschriftfelder (nach strip); leer = in Ordnung."""
    fehler: dict[str, str] = {}
    for feld in ANSCHRIFT_PFLICHTFELDER:
        if not (werte.get(feld) or "").strip():
            fehler[feld] = ANSCHRIFT_PFLICHT
    return fehler


def anschrift_luecken(eintrag) -> dict[str, str]:
    """Feldfehler der Anschrift-Pflichtfelder eines Kunden oder einer Firma."""
    return anschrift_pruefen(
        {f: getattr(eintrag, f) for f in ANSCHRIFT_PFLICHTFELDER},
    )


def anschrift_uebernehmen(eintrag, werte: dict) -> None:
    """Schreibt die acht Anschriftfelder an Kunde oder Firma.

    Verhalten je Feld unveraendert gegenueber den frueheren Kopien in
    kundenformular und firmenformular (strip, email/phone or None,
    bereinige_adresszeile2 mit dem Roh-Namen, normalisiere_land).
    """
    eintrag.name = werte["name"].strip()
    eintrag.address_line1 = werte["address_line1"].strip()
    eintrag.address_line2 = bereinige_adresszeile2(
        werte["name"], werte["address_line2"],
    )
    eintrag.zip_code = werte["zip_code"].strip()
    eintrag.city = werte["city"].strip()
    eintrag.country = normalisiere_land(werte["country"])
    eintrag.email = werte["email"].strip() or None
    eintrag.phone = werte["phone"].strip() or None
