"""Waechter: Belegart ist die einzige Regelquelle fuer Inhalt/Status/Vorstatus.

Verhalten: eine verengte Belegart (ohne datev_sent_at in mutable_after_finalize)
muss das erstmalige Setzen an einer gestellten Rechnung abweisen; die Original-
Belegart erlaubt es. Lint: Guards rufen pruefe_inhalt, pruefe_statusuebergang
und vorstatus_ermitteln nur mit art/Belegart auf, nicht mit losen Mengen.
"""
from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.services import invoice_guard as ig
from app.services.invoice_guard import InvoiceStateError, register_invoice_guard
from tests.test_invoice_guard import _invoice_with_item

register_invoice_guard()

SERVICES = Path(__file__).resolve().parents[1] / "app" / "services"
BELEG_GUARDS = ("invoice_guard.py", "aufstellung_guard.py")
KERN_FUNKTIONEN = ("pruefe_inhalt", "pruefe_statusuebergang", "vorstatus_ermitteln")
LOSE_MENGEN = ("FINALIZED", "MUTABLE_AFTER_FINALIZE", "ALLOWED_TRANSITIONS")


def test_belegart_mutable_ohne_datev_sent_at_weist_erstes_setzen_ab(pg_session, monkeypatch):
    """Mutation an der Belegart muss greifen: ohne datev_sent_at in mutable sperren."""
    verengt = replace(
        ig.RECHNUNG,
        mutable_after_finalize=ig.RECHNUNG.mutable_after_finalize - frozenset({"datev_sent_at"}),
    )
    monkeypatch.setattr(ig, "RECHNUNG", verengt)

    inv = _invoice_with_item(pg_session, status="issued")
    inv.datev_sent_at = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
    with pytest.raises(InvoiceStateError, match=r"unveränderlich \(GoBD\).*Feld"):
        pg_session.commit()
    pg_session.rollback()


def test_belegart_original_erlaubt_erstes_datev_sent_at(pg_session):
    """Kontrollfall: Original-Belegart laesst das erstmalige Setzen zu."""
    inv = _invoice_with_item(pg_session, status="issued")
    inv.datev_sent_at = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
    pg_session.commit()
    assert inv.datev_sent_at is not None


def _aufruf_bloecke(quelltext: str, name: str) -> list[tuple[int, str]]:
    """Aufrufe von name(...), Kommentarzeilen ignoriert; Startzeile + Argumenttext."""
    zeilen = quelltext.splitlines()
    bloecke: list[tuple[int, str]] = []
    i = 0
    while i < len(zeilen):
        code = zeilen[i].split("#", 1)[0]
        if f"{name}(" not in code:
            i += 1
            continue
        start = i + 1
        buf = [code]
        offen = code.count("(") - code.count(")")
        i += 1
        while offen > 0 and i < len(zeilen):
            teil = zeilen[i].split("#", 1)[0]
            buf.append(teil)
            offen += teil.count("(") - teil.count(")")
            i += 1
        # def name( und class-Kontexte sind keine Aufrufe der Kern-API
        kopf = buf[0].lstrip()
        if kopf.startswith("def ") or kopf.startswith("class "):
            continue
        bloecke.append((start, "\n".join(buf)))
    return bloecke


def test_beleg_guards_rufen_kern_nur_mit_belegart_auf():
    """In *_guard.py keine losen FINALIZED/MUTABLE/ALLOWED an die drei Kernfunktionen."""
    funde: list[str] = []
    for dateiname in BELEG_GUARDS:
        pfad = SERVICES / dateiname
        assert pfad.is_file(), f"fehlt: {dateiname}"
        text = pfad.read_text(encoding="utf-8")
        for fname in KERN_FUNKTIONEN:
            for start, block in _aufruf_bloecke(text, fname):
                for menge in LOSE_MENGEN:
                    if re.search(rf"\b{menge}\b", block):
                        funde.append(f"{dateiname}:{start}:{fname} mit {menge}")
    assert not funde, (
        "Kernfunktionen nur mit art/Belegart aufrufen, Mengen stehen in der Belegart: "
        + ", ".join(funde)
    )
