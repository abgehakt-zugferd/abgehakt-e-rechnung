"""325-4: eingaben_pruefen liefert Feldfehler in FELD_REIHENFOLGE, eine Quelle."""
from __future__ import annotations

from app.services import kundenformular as kform


class _Eintrag:
    vat_id = None


def test_eingaben_pruefen_folgt_feld_reihenfolge():
    fehler = kform.eingaben_pruefen(
        number="K-X",
        stamm={"country": "   ", "cc_emails": "kein-at"},
        vorgaben={"auftrag_steuer": "XX", "belegsprache_vorgabe": "fr"},
        bank_fehler={"bank_iban": "iban-kaputt", "bank_bic": "bic-kaputt"},
        vat_id="DE12345678",
        eintrag=_Eintrag(),
        nummer_belegt=True,
    )
    erwartet = [n for n in kform.FELD_REIHENFOLGE if n in fehler]
    assert list(fehler) == erwartet
    assert len(fehler) >= 6
