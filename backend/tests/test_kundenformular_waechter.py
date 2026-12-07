"""Waechter zur Kundenmaske (325-2 Markup-Einzigkeit, 325-8 gespeichert=1)."""
from __future__ import annotations

import re
from pathlib import Path

_VORLAGEN = Path(__file__).resolve().parents[1] / "app" / "templates"
_FELD_PARTIAL = _VORLAGEN / "partials" / "kunden_formular_feld.html"
_JINJA_KOMMENTAR = re.compile(r"\{#.*?#\}", re.S)


def test_aria_invalid_nur_im_feld_partial():
    """325-2: aria-invalid kommt in Vorlagen nur im Feld-Partial vor."""
    treffer = []
    for pfad in sorted(_VORLAGEN.rglob("*.html")):
        roh = pfad.read_text(encoding="utf-8")
        ohne_kommentar = _JINJA_KOMMENTAR.sub("", roh)
        if "aria-invalid" in ohne_kommentar:
            treffer.append(pfad.relative_to(_VORLAGEN).as_posix())
    assert treffer == ["partials/kunden_formular_feld.html"], treffer
    assert _FELD_PARTIAL.is_file()


def _liste(client, query: str) -> str:
    r = client.get(f"/customers{query}")
    if r.status_code in (301, 302, 303, 307, 308):
        r = client.get(r.headers["location"])
    assert r.status_code == 200
    return r.text


def test_gespeichert_hinweis_nur_bei_eins(client, pg_session):
    """325-8: Banner nur bei ?gespeichert=1, nicht bei true/ja."""
    assert "Gespeichert" in _liste(client, "?gespeichert=1")
    assert "Gespeichert" not in _liste(client, "?gespeichert=true")
    assert "Gespeichert" not in _liste(client, "?gespeichert=ja")
