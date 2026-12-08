"""Belegunabhaengige Formularfehler: Sortierung und erstes Fehlerfeld."""
from __future__ import annotations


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
