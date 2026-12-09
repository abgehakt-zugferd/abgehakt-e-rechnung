"""Belegunabhaengige Formularfehler: Sortierung, erstes Fehlerfeld, Statuscode.

400 statt Redirect oder stiller 200: die Maske bleibt offen, die Eingaben
stehen noch da, und nichts wurde gespeichert (Rechnung, Einrichtung, Kunde,
Firma - eine Konvention, #327).
"""
from __future__ import annotations

FORMULAR_ABGELEHNT = 400


def antwort_status(
    fehler: dict | None = None, meldung: str | None = None,
) -> int:
    """HTTP-Status fuer Formular-Neuanzeige: 200 ohne Fehler, sonst abgelehnt."""
    if fehler or meldung:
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
