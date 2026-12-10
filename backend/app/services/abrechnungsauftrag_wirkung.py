"""Aus einem angenommenen Uebergabebeleg werden Entwuerfe (abgehakt#22).

Getrennt vom Lesen, und zwar mit Absicht: `uebergabe_befund.py` beurteilt und
schreibt nichts, hier wird geschrieben und nicht mehr beurteilt. Erst der Knopf
"Als Rechnung anlegen" ruft diese Stelle auf.

Was hier entsteht, ist ein ENTWURF. Aus ihm wird ein Dokument durch
Finalisieren, und das bleibt menschlich; danach ist nur noch Storno moeglich.
Nichts wird automatisch finalisiert, nichts automatisch versendet.

Die Steuer entsteht HIER, aus dem Status des Kunden hinter der `partner_id` -
der Auftrag traegt sie nicht. Eine falsche Ableitung muss man deshalb im
Entwurf korrigieren koennen; die Betraege dagegen nicht (siehe invoice_guard
und das Bearbeitungsformular).
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models.company import Company
from app.models.customer import Customer
from app.models.invoice import Invoice, InvoiceItem
from app.services import auftragsschluessel
from app.services.archive_frist import berechne_archive_until
from app.services.belegsprache import darstellung, gespeicherte_belegsprache
from app.services.belegsprache.zahlungshinweis import zahlungstext_beim_speichern
from app.services.kundenvorgaben import entwurfs_vorbelegung
from app.services.invoice_number import generate_next_invoice_number
from app.services.kunde_zuordenbar import Zuordnung, kennung_aufloesen, meldung_fuer
from app.services.ersteinrichtung import ERSTEINRICHTUNG_OFFEN_MELDUNG
from app.services.rechnung.firma import eingerichtete_firma
from app.services.steuerstatus import (
    SteuerstatusFehler,
    steuer_fuer as _steuer_aus_status,
)
from app.services.leistungszeitraum_anzeige import zeitraum_text
from app.services.uebergabe_befund import Belegurteil, herleitungsbetrag
from app.zeit import heute, kalendertag
from app.services.uebergabe_eingang import merken
from app.services.protokoll import TYPCODE_BELEGART


class WirkungFehler(ValueError):
    """Aus diesem Beleg entsteht nichts."""


class BelegSchonVerarbeitet(WirkungFehler):
    """Zweimal eingelesen heisst einmal gewirkt."""


def steuer_fuer(kunde: Customer) -> tuple:
    """(Steuerkategorie, Satz) aus dem Status des Kunden."""
    try:
        return _steuer_aus_status(kunde)
    except SteuerstatusFehler as fehler:
        raise WirkungFehler(str(fehler)) from fehler


def _kunde(db: Session, partner_id) -> Customer:
    try:
        uuid.UUID(str(partner_id))
    except (ValueError, AttributeError, TypeError) as fehler:
        raise WirkungFehler(f"Keine Kundenkennung: {partner_id}") from fehler
    # Ein Kunde entsteht nur von Hand. Zuordnung ueber den Namen ist keine
    # Option: Namensgleichheit ist selten, aber wenn sie eintritt, landet
    # Geld beim Falschen. Deaktiviert und unbekannt bleiben getrennt (#173).
    lage, kunde = kennung_aufloesen(db, partner_id)
    if lage is Zuordnung.ZUORDENBAR:
        return kunde
    raise WirkungFehler(meldung_fuer(lage, partner_id=partner_id))


def _datum(wert) -> Optional[date]:
    return date.fromisoformat(wert) if wert else None


def _belegsprache_aus_vorgabe(kunde: Customer, von, bis):
    """Nur die Sprache der Kundenvorgabe; Kopf/Fuss/Hinweis bleiben ungenutzt.

    Dieselbe Quelle wie rechnungsauftrag_wirkung (Festlegung 15):
    entwurfs_vorbelegung + gespeicherte_belegsprache; NULL ergibt de.
    """
    vorgabe = entwurfs_vorbelegung(kunde, von, bis)
    return gespeicherte_belegsprache(vorgabe.belegsprache)


def _gutschrift_entwurf(
    db: Session,
    *,
    company: Company,
    kunde: Customer,
    belegart: str,
    kategorie: str,
    ausstellung: date,
    faellig: date,
    von,
    bis,
    schluessel,
    notiz: str,
    urteil: Belegurteil,
) -> Invoice:
    sprache = _belegsprache_aus_vorgabe(kunde, von, bis)
    zahlung = zahlungstext_beim_speichern(
        belegart, company.payment_terms_default, company,
        due_date=faellig, issue_date=ausstellung, customer=kunde,
        darstellung=darstellung(sprache),
    )
    entwurf = Invoice(
        invoice_number=generate_next_invoice_number(db, issue_date=ausstellung),
        customer_id=kunde.id,
        issue_date=ausstellung,
        due_date=faellig,
        service_period_start=von,
        service_period_end=bis,
        payment_terms=zahlung,
        buyer_reference=schluessel,
        notes=notiz,
        document_language=sprache,
        tax_category=kategorie,
        invoice_type=belegart,
        status="draft",
        uebergabe_beleg_id=urteil.beleg_id,
        uebergabe_beleg_sha256=urteil.beleg_sha256,
    )
    # Nachweis und Sperre wie bei der 380 (Festlegung 12): Ohne sie findet
    # dokument_zu die Gutschrift nie, und ein zweites Einlesen desselben
    # Auftrags legte sie doppelt an (#264). Der Leser verlangt den
    # Schluessel ab Fassung 1.8; ohne ihn bleibt der Entwurf ungesperrt.
    if schluessel is not None:
        auftragsschluessel.belegen(entwurf, schluessel)
    return entwurf


def _positionen_buchen(db: Session, entwurf: Invoice, gutschrift, satz) -> None:
    netto_summe = Decimal("0")
    steuer_summe = Decimal("0")
    for lfd, position in enumerate(gutschrift.get("positionen") or [], 1):
        # #163: Der Leser erzwingt die Geldform (genau zwei Nachkommastellen),
        # deshalb wird hier nicht gerundet - ein quantize ohne Rundungsart
        # machte aus "0.005" still eine 0.00, stillschweigend halb-gerade.
        netto = Decimal(str(position["netto"]))
        # Dieselbe kaufmaennische Herleitung wie im Leser, nicht ein zweites
        # Runden mit eigenem Tuning: hier wird gerechnet, also HALF_UP.
        steuer = herleitungsbetrag(netto, satz)
        db.add(InvoiceItem(
            invoice_id=entwurf.id,
            position=lfd,
            description=str(position.get("bezeichnung", "")).strip(),
            basis_netto=(position.get("herleitung") or {}).get("basis_netto"),
            satz=(position.get("herleitung") or {}).get("satz"),
            unit="Pauschal",
            quantity=Decimal("1"),
            unit_price=netto,
            tax_rate=satz,
            net_amount=netto,
            tax_amount=steuer,
            gross_amount=netto + steuer,
        ))
        netto_summe += netto
        steuer_summe += steuer

    entwurf.net_total = netto_summe
    entwurf.tax_total = steuer_summe
    entwurf.gross_total = netto_summe + steuer_summe
    entwurf.archive_until = berechne_archive_until(entwurf.issue_date)


def entwuerfe_anlegen(
    db: Session,
    urteil: Belegurteil,
    *,
    company: Optional[Company] = None,
    dateiname: Optional[str] = None,
) -> list:
    """Legt die Entwuerfe an und merkt den Beleg. Committet nicht.

    Alles oder nichts: entweder entstehen alle Gutschriften des Auftrags, oder
    es scheitert und der Aufrufer rollt zurueck.
    """
    if not urteil.angenommen:
        raise WirkungFehler("Aus einem abgelehnten Beleg entsteht nichts.")
    if urteil.bereits_verarbeitet:
        raise BelegSchonVerarbeitet(urteil.beleg_id or urteil.beleg_sha256)
    if not urteil.nutzlast:
        raise WirkungFehler("Der Beleg traegt keine Nutzlast.")

    if company is None:
        company = eingerichtete_firma(db)
        if company is None:
            raise WirkungFehler(ERSTEINRICHTUNG_OFFEN_MELDUNG)

    nutzlast = urteil.nutzlast
    # abrechnungsquartal ist optional und wird nicht mehr ausgegeben (#230).
    projekt = (nutzlast.get("projekt") or {}).get("name", "")
    # Ausstellungsdatum des Entwurfs ist der Kalendertag von erzeugt_am,
    # gerechnet in der festen Zeitzone Europe/Berlin (app.zeit.kalendertag;
    # erzeugt_am traegt nach § 2 immer UTC): Derselbe Beleg stellt zu jedem
    # Lesezeitpunkt am selben Tag aus. Faellig ist er 14 Tage spaeter, wie
    # die Voreinstellung des Anlegeformulars.
    ausstellung = kalendertag(urteil.erzeugt_am) if urteil.erzeugt_am else heute()
    faellig = ausstellung + timedelta(days=14)

    entwuerfe = []
    for gutschrift in nutzlast.get("gutschriften", []):
        belegart = TYPCODE_BELEGART.get(str(gutschrift.get("typcode")))
        if belegart is None:
            raise WirkungFehler(f"Unbekannter typcode {gutschrift.get('typcode')}")

        kunde = _kunde(db, (gutschrift.get("beteiligter") or {}).get("partner_id"))
        kategorie, satz = steuer_fuer(kunde)
        zeitraum = gutschrift.get("leistungszeitraum") or {}
        # BT-10: auftragsschluessel der Gutschrift, sonst weglassen (R74).
        # Das Protokoll (1.7) nennt ihn an gutschriften[] noch nicht; gelesen
        # wird er trotzdem, sobald er mitreist.
        schluessel = gutschrift.get("auftragsschluessel")
        if not isinstance(schluessel, str) or not schluessel:
            schluessel = None
        zeitraum_notiz = zeitraum_text(zeitraum)
        notiz = f"Abrechnungsauftrag {zeitraum_notiz}, {projekt}".strip(", ")
        von = _datum(zeitraum.get("von"))
        bis = _datum(zeitraum.get("bis"))

        entwurf = _gutschrift_entwurf(
            db, company=company, kunde=kunde, belegart=belegart,
            kategorie=kategorie, ausstellung=ausstellung, faellig=faellig,
            von=von, bis=bis, schluessel=schluessel, notiz=notiz, urteil=urteil,
        )
        db.add(entwurf)
        db.flush()
        _positionen_buchen(db, entwurf, gutschrift, satz)
        entwuerfe.append(entwurf)

    if not entwuerfe:
        raise WirkungFehler("Der Auftrag enthaelt keine Gutschrift.")

    merken(db, urteil, dateiname=dateiname)
    return entwuerfe
