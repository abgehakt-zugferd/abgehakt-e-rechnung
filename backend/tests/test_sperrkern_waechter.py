"""Architektur-Lint: GoBD-Guards lesen Vorwerte nur ueber den Sperrkern.

`__table__.c.` in den Guard-Modulen waere eine zweite Schreibweise derselben
DB-Abfrage (Vorwert / Spalte). Erlaubt bleibt das Muster nur im Kern selbst
(`sperrkern.py`); Kommentarzeilen zaehlen nicht.
"""
from pathlib import Path

SERVICES = Path(__file__).resolve().parents[1] / "app" / "services"
MUSTER = "__table__.c."


def _fundstellen(pfad: Path) -> list[str]:
    treffer: list[str] = []
    for nr, zeile in enumerate(pfad.read_text(encoding="utf-8").splitlines(), start=1):
        code = zeile.split("#", 1)[0]
        if MUSTER in code:
            treffer.append(f"{pfad.name}:{nr}")
    return treffer


def test_guards_ohne_eigene_table_c_abfrage():
    guards = sorted(
        p for p in SERVICES.glob("*_guard.py") if p.name != "sperrkern.py"
    )
    assert guards, "keine *_guard.py gefunden — Waechter greift ins Leere"
    funde: list[str] = []
    for pfad in guards:
        funde.extend(_fundstellen(pfad))
    assert not funde, (
        "Vorwert-/Spalten-Abfrage gehoert in den Sperrkern, nicht in die Guards: "
        + ", ".join(funde)
    )
