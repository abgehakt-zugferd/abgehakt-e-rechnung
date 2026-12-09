"""Gemeinsame Bausteine fuer Architektur-Lints ueber den Quelltext von app/.

Der Text ist dort die Regel selbst. Kommentarzeilen zaehlen nicht mit, sonst
haelt die Begruendung den Test gruen, waehrend der Aufruf darunter fehlt.
"""
from __future__ import annotations

import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
VORLAGEN = APP / "templates"
JINJA_KOMMENTAR = re.compile(r"\{#.*?#\}", re.S)


def py_zeilen_ohne_kommentar(pfad: Path) -> list[str]:
    return [
        z for z in pfad.read_text(encoding="utf-8").splitlines()
        if not z.lstrip().startswith("#")
    ]
