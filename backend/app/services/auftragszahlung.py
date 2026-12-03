"""Zahlungsvorgabe für Rechnungsaufträge, ohne erfundene Zahlungsfrist."""

from sqlalchemy import and_

from app.services.belegart import invoice_type_ungesetzt
from app.services.rechnung.fehler import RechnungFehler


def ist_rechnungsauftrag(invoice) -> bool:
    # Gleicher Schnitt wie ck_invoices_faelligkeit_oder_bedingungen /
    # Migration 032: nur invoice_type IS NULL. Das Formular-Alias
    # "standard" wird beim Speichern zu NULL; am Beleg steht es nicht.
    return bool(
        getattr(invoice, "auftragsschluessel", None)
        and getattr(invoice, "uebergabe_beleg_sha256", None)
        and getattr(invoice, "invoice_type", None) is None
    )


def ist_rechnungsauftrag_sql(model=None):
    """SQL-Zwilling zu ist_rechnungsauftrag: dieselbe Bedingung, eine Quelle.

    Kennzahlen und Listenfilter schliessen darueber aus, statt die drei
    Felder erneut zu formulieren. `model` defaultet auf Invoice.
    invoice_type nur ueber belegart.invoice_type_ungesetzt (#172).
    """
    if model is None:
        from app.models.invoice import Invoice
        model = Invoice
    return and_(
        model.auftragsschluessel.isnot(None),
        model.uebergabe_beleg_sha256.isnot(None),
        invoice_type_ungesetzt(model.invoice_type),
    )


def zahlungshinweis_aus_formular(
    text: str | None, company, kundenhinweis: str | None,
    bisher: str | None = None,
) -> str | None:
    """Formularwert für Rechnungsauftrag: Firmenvorgabe gilt nicht als Hinweis.

    Das Bearbeiten-Formular kann ein leeres Feld mit der Firmenfrist füllen;
    der Browser ist nicht vertrauenswürdig (#206). Ausnahmen: der Text ist
    zugleich der Zahlungshinweis des Kunden (dann ist es dessen Vorgabe),
    oder er steht schon am Beleg (`bisher`) — ein bereits übernommener
    Hinweis bleibt, auch wenn der Kunde seinen Hinweis später ändert (318-1,
    wie bei `uebernehmen`).
    """
    hinweis = (text or "").strip() or None
    if not hinweis:
        return None
    # Lazy: zahlungshinweis importiert dieses Modul auf Modulniveau.
    from app.services.belegsprache.zahlungshinweis import ist_firmen_zahlung_vorgabe
    # ist_firmen_zahlung_vorgabe ist auch für leeren Text True — hier schon gefiltert.
    if ist_firmen_zahlung_vorgabe(hinweis, company):
        if hinweis not in ((kundenhinweis or "").strip(), (bisher or "").strip()):
            return None
    return hinweis


def hinweis_fehlt(invoice) -> bool:
    return (
        invoice.status == "draft" and ist_rechnungsauftrag(invoice)
        and not (invoice.payment_terms or "").strip()
    )


def fehlermeldung(invoice) -> str:
    return (
        "Zahlungshinweis fehlt. Bitte beim Kunden hinterlegen und mit "
        "„Kundenvorgabe übernehmen“ in den Entwurf kopieren: "
        f"/customers/{invoice.customer_id}/bearbeiten"
    )


def finalisierung_pruefen(invoice) -> None:
    # Eigene Sperre, kein Doppel zum Validator: BR-CO-25 greift nur, wenn
    # weder BT-9 noch BT-20 gesetzt sind. Mit Termin ohne Hinweis liefe
    # Finalisieren sonst durch; die Meldung soll den Kundenpfad nennen.
    if hinweis_fehlt(invoice):
        raise RechnungFehler(400, fehlermeldung(invoice))


def uebernehmen(invoice) -> None:
    # Nur die offene Lücke füllen: spätere Stammdatenänderungen dürfen einen
    # bereits geprüften Hinweis am Beleg nicht unbemerkt überschreiben.
    if not hinweis_fehlt(invoice):
        raise RechnungFehler(400, "Nur fehlende Zahlungshinweise aus Rechnungsaufträgen übernehmen.")
    hinweis = (invoice.customer.zahlungshinweis or "").strip() if invoice.customer else ""
    if not hinweis:
        raise RechnungFehler(400, fehlermeldung(invoice))
    invoice.payment_terms = hinweis


def ohne_ueberweisungsaufforderung(invoice) -> bool:
    """BT-20 ohne BT-9 beschreibt die Zahlung allein, auch im PDF-Fuß."""
    return invoice.due_date is None and bool((invoice.payment_terms or "").strip())
