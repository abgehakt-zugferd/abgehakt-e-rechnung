"""HTML-Messung an der Kundenmaske: Felder, Selects, Feldfehler."""
from __future__ import annotations

import re
from html.parser import HTMLParser


class _TagMitId(HTMLParser):
    """Findet das Start-Tag mit gegebener id und sammelt seine Attribute."""

    def __init__(self, ziel_id: str):
        super().__init__()
        self.ziel_id = ziel_id
        self.attrs: dict[str, str | None] | None = None
        self.tag: str | None = None

    def handle_starttag(self, tag, attrs):
        if self.attrs is not None:
            return
        mapping = dict(attrs)
        if mapping.get("id") == self.ziel_id:
            self.tag = tag
            self.attrs = mapping


def tag_mit_id(html: str, feld_id: str) -> dict[str, str | None]:
    parser = _TagMitId(feld_id)
    parser.feed(html)
    assert parser.attrs is not None, f"Element id={feld_id} fehlt"
    return parser.attrs


def input_value(html: str, name: str) -> str:
    for m in re.finditer(r"<input\b[^>]*>", html, re.I):
        tag = m.group(0)
        if re.search(rf'\bname="{re.escape(name)}"', tag):
            wert = re.search(r'\bvalue="([^"]*)"', tag)
            return wert.group(1) if wert else ""
    raise AssertionError(f"input name={name} fehlt")


def textarea(html: str, name: str) -> str:
    m = re.search(
        rf'<textarea\b[^>]*name="{re.escape(name)}"[^>]*>(.*?)</textarea>',
        html,
        re.I | re.S,
    )
    assert m, f"textarea name={name} fehlt"
    return m.group(1)


def selected(html: str, name: str) -> str:
    m = re.search(
        rf'<select\b[^>]*name="{re.escape(name)}"[^>]*>(.*?)</select>',
        html,
        re.I | re.S,
    )
    assert m, f"select name={name} fehlt"
    block = m.group(1)
    for opt in re.finditer(r"<option\b([^>]*)>", block, re.I):
        attrs = opt.group(1)
        if re.search(r"\bselected\b", attrs):
            wert = re.search(r'\bvalue="([^"]*)"', attrs)
            assert wert, f"selected option ohne value in {name}"
            return wert.group(1)
    raise AssertionError(f"keine selected option in {name}")


def assert_eingaben_im_html(html: str, daten: dict, *, ohne: set[str]):
    """Jedes geaenderte Feld ausser den fehlerhaften traegt den eingegebenen Wert."""
    text_felder = (
        "customer_number", "name", "address_line1", "address_line2",
        "zip_code", "city", "vat_id", "tax_number", "email", "phone",
        "cc_emails", "bank_iban", "bank_bic", "bank_name",
    )
    for feld in text_felder:
        if feld in ohne:
            continue
        assert input_value(html, feld) == daten[feld], feld
    for feld in ("notes", "kopftext", "fusstext", "zahlungshinweis"):
        if feld in ohne:
            continue
        assert textarea(html, feld) == daten[feld], feld
    for feld in ("country", "auftrag_steuer", "belegsprache_vorgabe", "is_active"):
        if feld in ohne:
            continue
        assert selected(html, feld) == daten[feld], feld


def assert_feldfehler(html: str, feld: str, meldung: str):
    """Feldfehler sitzt am Element mit id=<feld>, nicht irgendwo auf der Seite."""
    attrs = tag_mit_id(html, feld)
    assert attrs.get("aria-invalid") == "true", (
        f"id={feld} ohne aria-invalid=true (Attrs={attrs})"
    )
    assert attrs.get("aria-describedby") == f"{feld}-fehler", feld
    m = re.search(
        rf'id="{re.escape(feld)}-fehler"[^>]*>(.*?)</',
        html,
        re.I | re.S,
    )
    assert m, f"Fehlerlement {feld}-fehler fehlt"
    assert meldung in m.group(1)
    assert 'role="alert"' in html
    assert f'href="#{feld}"' in html


def snapshot_kunde(kunde) -> dict:
    return {
        "customer_number": kunde.customer_number,
        "name": kunde.name,
        "address_line1": kunde.address_line1,
        "address_line2": kunde.address_line2,
        "zip_code": kunde.zip_code,
        "city": kunde.city,
        "country": kunde.country,
        "vat_id": kunde.vat_id,
        "tax_number": kunde.tax_number,
        "email": kunde.email,
        "phone": kunde.phone,
        "cc_emails": kunde.cc_emails,
        "notes": kunde.notes,
        "bank_iban": kunde.bank_iban,
        "bank_bic": kunde.bank_bic,
        "bank_name": kunde.bank_name,
        "auftrag_steuer": kunde.auftrag_steuer,
        "kopftext": kunde.kopftext,
        "fusstext": kunde.fusstext,
        "zahlungshinweis": kunde.zahlungshinweis,
        "belegsprache_vorgabe": kunde.belegsprache_vorgabe,
        "is_active": kunde.is_active,
    }


def assert_kunde_unveraendert(pg_session, kunde, snap: dict):
    assert not pg_session.is_modified(kunde)
    assert kunde not in pg_session.dirty
    for feld, wert in snap.items():
        assert getattr(kunde, feld) == wert, feld
