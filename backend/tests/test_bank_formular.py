"""Ein Baustein fuer Bankfelder in Kunden- und Firmenmaske (323-1b, kein Doppel).

Feldfehler und Uebernahme stehen einmal in app.services.bankverbindung; beide
Masken rufen sie. Kreuztest: Kunde und Firma bekommen aus derselben Eingabe
dieselben Feldfehler bzw. dieselben gespeicherten Werte.
"""

import pytest

from app.models.company import Company
from app.models.customer import Customer
from app.services.bankverbindung import bank_feldfehler, bank_uebernehmen, pruefe_bic, pruefe_iban
from tests.probe_daten import IBAN_PROBE


def test_feldfehler_je_feld():
    fehler = bank_feldfehler("DE00 kaputt", "XX")
    assert fehler == {
        "bank_iban": pruefe_iban("DE00 kaputt"),
        "bank_bic": pruefe_bic("XX"),
    }
    assert all(fehler.values())


def test_gueltige_eingabe_ohne_fehler():
    assert bank_feldfehler(IBAN_PROBE, "") == {}


@pytest.mark.parametrize("modell", [Customer, Company])
def test_uebernehmen_normalisiert_gleich_fuer_kunde_und_firma(modell):
    eintrag = modell()
    bank_uebernehmen(eintrag, {
        "bank_iban": IBAN_PROBE.lower(), "bank_bic": "", "bank_name": "  Probebank  ",
    })
    assert (eintrag.bank_iban, eintrag.bank_bic, eintrag.bank_name) == (
        IBAN_PROBE, None, "Probebank",
    )
