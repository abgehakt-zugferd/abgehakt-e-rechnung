"""Architektur-Lint: GoBD-Guards lesen Vorwerte und Beleg-Sperren nur ueber den Kern.

`__table__.c.` und `select(` sowie Inhaltssperre, Statusuebergangs-Meldung,
Beleg-Hard-Delete und Session-Listener-Registrierung gehoeren in den Sperrkern;
Kommentarzeilen zaehlen nicht. customer_guard und aufstellung_storno_guard
bleiben fachlich ausserhalb der Beleg-Kern-Lints (select-Ausnahme unten).
"""
from pathlib import Path

SERVICES = Path(__file__).resolve().parents[1] / "app" / "services"
BELEG_GUARDS = ("invoice_guard.py", "aufstellung_guard.py")

# select( in *_guard.py ist grundsaetzlich verboten (Vorwert gehoert in den Kern).
# Ausnahmen nur mit Grund; Eintrag entfernen heisst: der Guard darf kein select mehr.
SELECT_AUSNAHMEN: dict[str, str] = {
    "aufstellung_storno_guard.py": (
        "pruefe_aufhebung ergaenzt Pending-Stornos um persistierte Zeilen per "
        "select; Beleg-Kern deckt das noch nicht (Folge 326-9)."
    ),
}


def _fundstellen(pfad: Path, muster: str) -> list[str]:
    treffer: list[str] = []
    for nr, zeile in enumerate(pfad.read_text(encoding="utf-8").splitlines(), start=1):
        code = zeile.split("#", 1)[0]
        if muster in code:
            treffer.append(f"{pfad.name}:{nr}")
    return treffer


def _alle_guards() -> list[Path]:
    guards = sorted(SERVICES.glob("*_guard.py"))
    assert guards, "keine *_guard.py gefunden - Waechter greift ins Leere"
    return guards


def test_guards_ohne_eigene_table_c_abfrage():
    funde: list[str] = []
    for pfad in _alle_guards():
        funde.extend(_fundstellen(pfad, "__table__.c."))
    assert not funde, (
        "Vorwert-/Spalten-Abfrage gehoert in den Sperrkern, nicht in die Guards: "
        + ", ".join(funde)
    )


def test_guards_ohne_eigenes_select():
    """select( in *_guard.py nur mit begruendeter Ausnahme (je Eintrag ein Grund)."""
    funde: list[str] = []
    for pfad in _alle_guards():
        treffer = _fundstellen(pfad, "select(")
        if pfad.name in SELECT_AUSNAHMEN:
            assert SELECT_AUSNAHMEN[pfad.name].strip(), (
                f"Ausnahme {pfad.name} braucht einen Grund"
            )
            assert treffer, (
                f"tote select-Ausnahme {pfad.name}: kein select( mehr, Eintrag streichen"
            )
            continue
        funde.extend(treffer)
    assert not funde, (
        "select( gehoert in den Sperrkern, nicht in die Guards "
        "(oder begruendete Ausnahme in SELECT_AUSNAHMEN): "
        + ", ".join(funde)
    )
    for name in SELECT_AUSNAHMEN:
        assert (SERVICES / name).is_file(), f"tote select-Ausnahme: {name}"


def test_beleg_guards_ohne_doppel_der_kernregeln():
    """Inhaltssperre, Statusmeldung, Hard-Delete-Beleg, event.listen: nur im Kern."""
    musters = (
        "column_attrs",
        "Illegaler Statusübergang",
        "dürfen nicht gelöscht werden (GoBD)",
        "event.listen",
    )
    funde: list[str] = []
    for name in BELEG_GUARDS:
        pfad = SERVICES / name
        assert pfad.is_file(), f"fehlt: {name}"
        for muster in musters:
            funde.extend(_fundstellen(pfad, muster))
    assert not funde, (
        "Beleg-Kernregeln gehoeren in den Sperrkern (eine Implementierung): "
        + ", ".join(funde)
    )


def test_beteiligte_status_nur_im_beleg_kern():
    """beteiligte_status( nur Definition in sperrkern.py und Aufruf in sperrkern_beleg.py."""
    funde: list[str] = []
    for pfad in sorted(SERVICES.glob("*.py")):
        for nr, zeile in enumerate(pfad.read_text(encoding="utf-8").splitlines(), start=1):
            code = zeile.split("#", 1)[0]
            if "beteiligte_status(" not in code:
                continue
            if pfad.name == "sperrkern.py" and code.lstrip().startswith("def "):
                continue
            if pfad.name == "sperrkern_beleg.py":
                continue
            funde.append(f"{pfad.name}:{nr}")
    assert not funde, (
        "beteiligte_status gehoert in den Beleg-Kern (eine Kind-Pruefung): "
        + ", ".join(funde)
    )
