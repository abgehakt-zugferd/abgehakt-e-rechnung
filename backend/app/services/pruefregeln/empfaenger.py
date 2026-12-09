"""§ 14 Abs. 4 Nr. 1 UStG – Leistungsempfänger."""
from decimal import Decimal

from app.services.belegrollen import besetzung
from app.services.kunde_zuordenbar import Zuordnung, meldung_fuer, zuordnung_von
from app.services.pruefregeln.anschrift import anschrift_befunde
from app.services.pruefregeln.befund import Issue
from app.services.pruefregeln.kontext import Pruefkontext
from app.services.pruefregeln.ust_id import ust_id_befunde
from app.services.steuerkategorie_land import (
    ae_ausland_mit_fremdem_ust_id_praefix,
    ae_inland_mit_fremder_ust_id,
    kategorie_passt_zum_land,
)


def _ae_land_ust_id_befunde(invoice, tax_category, customer) -> list[Issue]:
    """AE gegen Kundenland und USt-IdNr. (#275 Fehler, #314 Warnung)."""
    befunde: list[Issue] = []
    # AE an DE mit fremder USt-IdNr. (#275): nur am Entwurf, gestellte Belege
    # werden beim erneuten Pruefen nicht ungueltig (wie die Zuordnung oben).
    if getattr(invoice, "status", None) == "draft":
        widerspruch = ae_inland_mit_fremder_ust_id(
            tax_category, customer.country, customer.vat_id)
        if widerspruch:
            befunde.append(Issue(
                "AE_DOMESTIC_FOREIGN_VAT_ID", "error", widerspruch, "customer.country"))
    # AE an Auslandskunde, USt-IdNr.-Praefix passt nicht zum Land (#314):
    # Warnung, kein Fehler — deutsche USt-IdNr. kann § 13b Abs. 2 UStG sein.
    # Laeuft fuer jeden Status; Warnungen machen den Beleg nicht ungueltig.
    praefix_hinweis = ae_ausland_mit_fremdem_ust_id_praefix(
        tax_category, customer.country, customer.vat_id)
    if praefix_hinweis:
        befunde.append(Issue(
            "AE_VAT_ID_COUNTRY_MISMATCH", "warning", praefix_hinweis,
            "customer.vat_id",
        ))
    return befunde


def _anschrift_des_erwerbers(kontext: Pruefkontext, customer) -> list[Issue]:
    # Unbekannter Typ: kein Rollentausch (besetzung wuerde werfen); Kunde bleibt
    # Empfaenger wie vor #335. INVOICE_TYPE_INVALID kommt aus belegbezug.
    if kontext.belegart is None:
        return anschrift_befunde(customer, rolle="buyer", ist_firma=False)
    rollen = besetzung(kontext.invoice, kontext.company, customer)
    return anschrift_befunde(
        rollen.erwerber, rolle="buyer",
        ist_firma=not rollen.verkaeufer_ist_firma,
    )


def _empfaenger_hinweise(invoice, tax_category, customer) -> list[Issue]:
    # Hoher Rechnungsbetrag ohne USt-IdNr. des Empfängers → Hinweis (kein harter Fehler).
    # § 14a Abs. 1 UStG verlangt die USt-IdNr. des Empfängers nur bei Leistungen i.S.d.
    # § 3a Abs. 2 UStG (grenzüberschreitend/Reverse Charge, Kategorie AE) bzw.
    # § 14a Abs. 3 UStG (innergemeinschaftliche Lieferung, Kategorie K),
    # nicht generell bei inländischen B2B-Rechnungen über 10.000 €. Eine inländische Rechnung
    # über 10.000 € an einen Kunden ohne USt-IdNr. ist zulässig und darf nicht blockiert werden.
    befunde: list[Issue] = []
    gross = invoice.gross_total
    if gross > Decimal("10000") and not customer.vat_id:
        befunde.append(Issue(
            "HIGH_VALUE_NO_BUYER_VAT_ID", "warning",
            f"Rechnungsbetrag {gross:.2f} € übersteigt 10.000 €. "
            f"Bei B2B-Geschäften wird die Angabe der USt-IdNr. des Leistungsempfängers empfohlen.",
            "customer.vat_id"
        ))
    # Steuerkategorie gegen das Land des Kunden (#145): Warnung, kein harter
    # Fehler, weil Ausnahmen im Einzelfall zulässig bleiben. Die Regeln und
    # Warntexte stehen im Modul steuerkategorie_land.py.
    hinweis = kategorie_passt_zum_land(tax_category, customer.country)
    if hinweis:
        befunde.append(Issue(
            "TAX_CATEGORY_COUNTRY_MISMATCH", "warning", hinweis, "tax_category"
        ))
    if customer.vat_id:
        # Formatfehler nur am Entwurf bei AE/K (#314/#317): wie #173/#275 oben
        # laeuft /pruefen fuer jeden Status; eine Bestandsnummer, die Speichern
        # durchlaesst, darf gestellte Belege nicht ungueltig speichern.
        # AE/K: Pflichtangabe (§ 14a UStG) und ZM — sonst immer nur Warnung.
        schwere = (
            "error"
            if getattr(invoice, "status", None) == "draft"
            and tax_category in ("AE", "K")
            else "warning"
        )
        befunde.extend(ust_id_befunde(
            customer, prefix="BUYER", field="customer.vat_id",
            format_severity=schwere,
        ))
    return befunde


def pruefe_leistungsempfaenger(kontext: Pruefkontext) -> list[Issue]:
    invoice = kontext.invoice
    tax_category = kontext.steuerkategorie
    customer = invoice.customer
    if not customer:
        return [Issue("BUYER_MISSING", "error", "Kein Kunde zugeordnet.", "customer_id")]
    # Zuordnung nur am Entwurf (#173): /pruefen laeuft fuer jeden Status und
    # wuerde sonst gestellte Belege nach Spaet-Deaktivierung ungueltig speichern.
    # Status steht am Beleg (Pruefkontext.invoice); Finalisieren allein reicht
    # nicht, weil Entwuerfe auch ueber /pruefen und speichern geprueft werden.
    if getattr(invoice, "status", None) == "draft":
        lage = zuordnung_von(customer)
        if lage is not Zuordnung.ZUORDENBAR:
            return [Issue(
                "BUYER_NOT_ASSIGNABLE", "error", meldung_fuer(lage), "customer_id",
            )]
    befunde: list[Issue] = _ae_land_ust_id_befunde(invoice, tax_category, customer)
    befunde.extend(_anschrift_des_erwerbers(kontext, customer))
    befunde.extend(_empfaenger_hinweise(invoice, tax_category, customer))
    return befunde
