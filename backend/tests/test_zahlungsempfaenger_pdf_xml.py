"""PDF und XML tragen dieselbe IBAN-Entscheidung aus zahlungs_empfaenger (#340).

Kreuz: Belegart x ohne_ueberweisungsaufforderung x IBAN vorhanden.
Zusicherung mit Literalen: die Probe-IBAN steht im PDF-Text genau dann in der
XML (ram:IBANID). Fall 337-3: Rechnung ohne Faelligkeit mit Zahlungshinweis,
Firma hat IBAN -> weder PDF noch XML tragen die IBAN.
Mustang: jede erzeugte XML laeuft durch validate (Skip nur wenn JAR fehlt;
CI mit MUSTANG_ERWARTET=1 macht fehlendes JAR rot).

Die jeweils ANDERE IBAN darf nie erscheinen (344-1): Bei Gutschrift und
Selbstabrechnung traegt die Firma immer IBAN_FIRMA_PROBE; stuende sie im PDF-Fuss
oder in der XML, forderte der Beleg Zahlung an die Firma, obwohl der Kunde das
Geld bekommt (#18). self_billing braucht Kunden-USt-IdNr. (Seller-Rolle,
BR-CO-26/BR-S-02).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import mustang, pdf_generator, zugferd_xml
from tests.factories import company_stub, customer_stub, zugferd_invoice_stub
from tests.helpers import mustang_befund, pdf as pdf_hilfe
from tests.probe_daten import IBAN_FIRMA_PROBE, IBAN_PROBE, UST_DE_PROBE
from tests.test_zugferd_xml import _parse, _text

_HINWEIS = "Zahlungshinweis Probe ohne Faelligkeit."
_BIC = "ABCDDEFF"


def _iban_fuer(belegart_wert: str | None) -> str:
    return IBAN_PROBE if belegart_wert in ("credit_note", "self_billing") else IBAN_FIRMA_PROBE


def _andere_iban(belegart_wert: str | None) -> str:
    return IBAN_FIRMA_PROBE if _iban_fuer(belegart_wert) == IBAN_PROBE else IBAN_PROBE


def _beleg(belegart_wert: str | None, *, ohne: bool, iban_da: bool):
    iban = _iban_fuer(belegart_wert) if iban_da else None
    if belegart_wert in ("credit_note", "self_billing"):
        # 389: Kunde ist Seller -> BR-CO-26/BR-S-02 brauchen seine USt-IdNr.
        kunde_kw = dict(bank_iban=iban, bank_bic=_BIC if iban else None)
        if belegart_wert == "self_billing":
            kunde_kw["vat_id"] = UST_DE_PROBE
        kunde = customer_stub(**kunde_kw)
        firma = company_stub(
            bank_iban=IBAN_FIRMA_PROBE, bank_bic=_BIC, bank_name="Probebank",
        )
    else:
        kunde = customer_stub(bank_iban=None)
        firma = company_stub(
            bank_iban=iban, bank_bic=_BIC if iban else None,
            bank_name="Probebank" if iban else None,
        )
    kw = dict(
        invoice_type=belegart_wert,
        customer=kunde,
        due_date=None if ohne else date(2026, 6, 25),
        payment_terms=_HINWEIS if ohne else "Zahlbar innerhalb 14 Tagen.",
    )
    if belegart_wert == "credit_note":
        kw["original_invoice_id"] = 1
        kw["original_invoice"] = SimpleNamespace(
            invoice_number="RE-ORIG-340", issue_date=date(2026, 1, 15),
        )
    return zugferd_invoice_stub(**kw), firma


def _xml_iban(xml: str) -> str | None:
    root = _parse(xml)
    pfad = (
        ".//ram:ApplicableHeaderTradeSettlement"
        "/ram:SpecifiedTradeSettlementPaymentMeans"
        "/ram:PayeePartyCreditorFinancialAccount/ram:IBANID"
    )
    return _text(root, pfad)


def _mustang(xml: str, tmp_path: Path) -> None:
    pfad = tmp_path / "beleg.xml"
    pfad.write_text(xml, encoding="utf-8")
    mustang_befund.gueltig(mustang.validate(pfad), "Mustang XML")


_FAELLE = [
    pytest.param(None, False, True, id="rechnung_mit_termin_iban"),
    pytest.param(None, False, False, id="rechnung_mit_termin_ohne_iban"),
    pytest.param(None, True, True, id="rechnung_337_3_ohne_termin_iban"),
    pytest.param(None, True, False, id="rechnung_ohne_termin_ohne_iban"),
    pytest.param("credit_note", False, True, id="credit_note_mit_termin_iban"),
    pytest.param("credit_note", False, False, id="credit_note_mit_termin_ohne_iban"),
    pytest.param("credit_note", True, True, id="credit_note_ohne_termin_iban"),
    pytest.param("credit_note", True, False, id="credit_note_ohne_termin_ohne_iban"),
    pytest.param("self_billing", False, True, id="self_billing_mit_termin_iban"),
    pytest.param("self_billing", False, False, id="self_billing_mit_termin_ohne_iban"),
    pytest.param("self_billing", True, True, id="self_billing_ohne_termin_iban"),
    pytest.param("self_billing", True, False, id="self_billing_ohne_termin_ohne_iban"),
]


@pytest.mark.parametrize("belegart_wert,ohne,iban_da", _FAELLE)
def test_iban_steht_in_pdf_genau_dann_in_xml(
    tmp_path, belegart_wert, ohne, iban_da,
):
    inv, firma = _beleg(belegart_wert, ohne=ohne, iban_da=iban_da)
    iban = _iban_fuer(belegart_wert)
    pdf_pfad = tmp_path / "beleg.pdf"
    pdf_generator.generate_pdf(inv, firma, pdf_pfad)
    pdf_text = pdf_hilfe.text(pdf_pfad)
    xml = zugferd_xml.generate_xml(inv, firma)
    xml_iban = _xml_iban(xml)
    erwartet = iban_da and not ohne
    assert (iban in pdf_text) is erwartet, (
        f"PDF IBAN-Literal: erwartet={erwartet}, pdf_hat={iban in pdf_text}, "
        f"beleg={belegart_wert}, ohne={ohne}, iban_da={iban_da}"
    )
    assert (xml_iban == iban) is erwartet, (
        f"XML ram:IBANID: erwartet={erwartet}, xml_iban={xml_iban!r}, "
        f"beleg={belegart_wert}, ohne={ohne}, iban_da={iban_da}"
    )
    andere = _andere_iban(belegart_wert)
    assert andere not in pdf_text, f"PDF traegt fremde IBAN {andere}"
    assert andere not in xml, f"XML traegt fremde IBAN {andere}"
    if belegart_wert is None and ohne and iban_da:
        # 337-3 ausdruecklich: Rechnung ohne Faelligkeit mit Zahlungshinweis.
        assert IBAN_FIRMA_PROBE not in pdf_text
        assert xml_iban is None
        assert IBAN_FIRMA_PROBE not in xml
    _mustang(xml, tmp_path)
