"""Belegunabhaengige Formularfehler: Sortierung, erstes Fehlerfeld, Statuscode.

400 statt Redirect oder stiller 200: die Maske bleibt offen, die Eingaben
stehen noch da, und nichts wurde gespeichert (Rechnung, Einrichtung, Kunde,
Firma - eine Konvention, #327).

Anzeige ist keine Ablehnung. Nur was die Eingabe zurueckweist, geht an
antwort_status; eine blosse Meldung auf der Seite (GET mit Bestands-USt oder
?vies_error=, VIES-Auskunft nach Speichern mit saved=True, GET
/settings/?error= nach Redirect) bleibt 200.
"""
from __future__ import annotations

FORMULAR_ABGELEHNT = 400


def antwort_status(*ablehnungen) -> int:
    """HTTP-Status: 400 wenn mindestens eine Ablehnung truthy ist, sonst 200."""
    if any(ablehnungen):
        return FORMULAR_ABGELEHNT
    return 200


def fehler_ordnen(fehler: dict[str, str], reihenfolge: tuple[str, ...]) -> dict[str, str]:
    """Ordnet Feldfehler nach Dokumentreihenfolge; unbekannte Felder ans Ende."""
    geordnet = {name: fehler[name] for name in reihenfolge if name in fehler}
    for name, msg in fehler.items():
        if name not in geordnet:
            geordnet[name] = msg
    return geordnet


def erstes_fehlerfeld(
    fehler: dict[str, str], reihenfolge: tuple[str, ...],
) -> str | None:
    """Erstes fehlerhaftes Feld in Formularreihenfolge (fuer autofocus)."""
    for name in reihenfolge:
        if name in fehler:
            return name
    return next(iter(fehler), None)
