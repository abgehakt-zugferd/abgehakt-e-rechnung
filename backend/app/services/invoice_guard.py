"""
GoBD-Unveränderlichkeit für Rechnungen (Invoice), erzwungen auf Session-Ebene —
kein Codepfad (Router, Skript, SQLAlchemy-Shell) kann sie umgehen.

  draft     → issued            (finalisieren)
  issued    → paid | cancelled
  paid      → (nichts; Endstatus)
  cancelled → (nichts; Endstatus)

Regeln (docs/ARCHITEKTUR.md, „Kritische Regeln — niemals brechen"):
  - Finalisierte Rechnungen (issued/paid/cancelled) sind INHALTLICH unveränderlich.
    Nur Metadaten dürfen sich noch ändern: `status` (per erlaubtem Übergang),
    `datev_sent_at` (Versandzeitpunkt), `bezahlt_am` (nur mit issued→paid) und
    `updated_at` (Auto-Timestamp).
  - Rechnungen werden NIE hard-gelöscht (auch keine Entwürfe) — nur `cancelled`/Storno.
  - Entwürfe (draft) bleiben frei bearbeitbar.

MUSS vor register_audit_listeners() registriert werden (analog booking_guard):
wirft der Guard erst nach dem Audit-before_flush, blieben dessen Pending-Einträge
in session.info liegen und würden als Geister-Audit-Zeilen geschrieben.
"""
from sqlalchemy import event, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import get_history

from app.models.invoice import Invoice, InvoiceItem
from app.services.belegart import ist_storno
from app.services.bezahlt_am import (
    BezahltAmFehler,
    BezahltTrotzGutschrift,
    absichern_bezahlt,
    parse_bezahlt_am,
)
from app.services import sperrkern
from app.services.zahlungsdatum_durchlass import grund_fuer
from app.zeit import heute

FINALIZED: set[str] = {"issued", "paid", "cancelled"}

# `discarded` (#145) ist der verworfene ENTWURF — nicht `cancelled` (das ist der
# gestellte, stornierte Beleg mit PDF und XML). Er existiert, weil Rechnungen nie
# hart gelöscht werden dürfen und die Nummer schon beim Entwurf vergeben ist: der
# Datensatz bleibt und erklärt die Nummernlücke. Aus `discarded` führt kein Weg
# direkt in einen Belegstatus — erst zurückholen, dann finalisieren.
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"issued", "discarded"},
    "discarded": {"draft"},
    "issued": {"paid", "cancelled"},
    "paid": set(),
    "cancelled": set(),
}

# Felder, die auch NACH Finalisierung noch geschrieben werden dürfen — Metadaten,
# kein Rechnungsinhalt. `status` wird separat über ALLOWED_TRANSITIONS geprüft.
# `auftragsschluessel_offen` ist dabei Sonderfall (Festlegung 12): erlaubt ist
# nach dem Finalisieren nur das LEEREN; das Prüfen der Richtung steht unten.
MUTABLE_AFTER_FINALIZE: set[str] = {
    "status", "datev_sent_at", "kunde_zugestellt_am", "bezahlt_am",
    "auftragsschluessel_offen", "updated_at",
}

# Session-Schlüssel für die in DIESER Transaktion neu erzeugten Rechnungen. Sie
# werden erst mit dem Commit „unveränderlich"; ihre schrittweise Befüllung (z. B.
# Storno: Invoice als 'issued' anlegen → flush → zugferd_xml setzen → commit)
# ist Erstellung, keine Manipulation und darf nicht am Guard scheitern.
# Es werden die Invoice-OBJEKTE gehalten (nicht id()), damit über mehrere Flushes
# hinweg auch ihre – erst beim Flush vergebene – UUID gelesen werden kann; das
# ordnet neu erzeugte Positionen ihrer neuen (noch nicht committeten) Rechnung zu.
_NEW_KEY = "_invoice_guard_new_this_txn"

_registered = False


class InvoiceStateError(RuntimeError):
    """Verstoß gegen die GoBD-Unveränderlichkeit/Statusmaschine der Rechnungen."""


def _vorheriger_parent_status(session: Session, item: InvoiceItem) -> str | None:
    """Committeten Status der Rechnung, zu der die Position VOR dem Umhängen gehörte.

    `item.invoice_id` trägt nach einer Änderung schon den neuen Wert (#120). Der alte
    wird aus der Datenbank gelesen, nicht aus der History: die ist leer, wenn das
    Attribut vor dem Setzen nie geladen war. None bei neuen Positionen."""
    if not get_history(item, "invoice_id").has_changes():
        return None
    items = InvoiceItem.__table__
    invoices = Invoice.__table__
    return session.execute(
        select(invoices.c.status)
        .join(items, items.c.invoice_id == invoices.c.id)
        .where(items.c.id == item.id)
    ).scalar()


def _guard_item(session: Session, item: InvoiceItem, new_invoices: set) -> None:
    """Positionen einer finalisierten Rechnung sind unveränderlich (GoBD) —
    kein Ändern, Löschen, Nachschieben oder Umhängen (audit.py auditiert Items bewusst
    nicht, daher ist der Guard hier die einzige Verteidigungslinie)."""
    parent = sperrkern.parent_status(
        session, item, new_invoices,
        parent_attr="invoice", fk_attr="invoice_id", model=Invoice,
    )
    if parent in FINALIZED or _vorheriger_parent_status(session, item) in FINALIZED:
        raise InvoiceStateError(
            "Positionen einer finalisierten Rechnung sind unveränderlich (GoBD) — "
            "Korrektur nur per Storno."
        )


def _pruefe_statusuebergang(session, obj, old_status, status_hist) -> None:
    if not status_hist.has_changes():
        return
    new_status = status_hist.added[0] if status_hist.added else None
    if new_status not in ALLOWED_TRANSITIONS.get(old_status, set()):
        raise InvoiceStateError(
            f"Illegaler Statusübergang {old_status!r} → {new_status!r}."
        )
    # Eine gestellte Gutschrift ist endgueltig (Issue #142): storniert,
    # lebte das Original wieder auf und steckte fest. Die Route sagt
    # vorher freundlich, was stattdessen zu tun ist (storno.pruefe_stornierbar).
    if new_status == "cancelled" and ist_storno(obj.invoice_type):
        raise InvoiceStateError(
            "Eine gestellte Gutschrift ist endgueltig und laesst sich nicht "
            "stornieren (#142). Korrektur ueber eine neue Rechnung zum Original."
        )
    # Bezahlt: Zahlungsdatum Pflicht; Gutschrift- und Datumsregel
    # aus bezahlt_am.absichern_bezahlt (eine Quelle mit der Route, #174).
    if new_status == "paid":
        try:
            absichern_bezahlt(session, obj, heute=heute())
        except (BezahltTrotzGutschrift, BezahltAmFehler) as exc:
            raise InvoiceStateError(str(exc)) from exc


def _pruefe_bezahlt_am(session, obj, old_status, status_hist) -> None:
    # Zahlungsdatum: nur mit issued → paid setzen, danach forward-only
    # (Entscheidung 2026-09-30). In MUTABLE_AFTER_FINALIZE, damit das Setzen
    # beim erlaubten Statuswechsel nicht an der allgemeinen Sperre scheitert.
    ba_hist = get_history(obj, "bezahlt_am")
    if not ba_hist.has_changes():
        return
    old_ba = ba_hist.deleted[0] if ba_hist.deleted else session.execute(
        select(Invoice.__table__.c.bezahlt_am)
        .where(Invoice.__table__.c.id == obj.id)
    ).scalar()
    new_ba = ba_hist.added[0] if ba_hist.added else None
    korrektur = (
        old_ba is not None and new_ba is not None
        and obj.status == "paid" and not status_hist.has_changes()
        and grund_fuer(session, obj.id) is not None
    )
    if korrektur:
        # Der einzige Durchlass (#278): protokollierte Korrektur mit Grund.
        # Dieselbe Datumsregel wie beim Setzen; die Gutschrift-Sperre
        # gehoert zum Wechsel nach paid, nicht zur Korrektur.
        try:
            parse_bezahlt_am(new_ba.isoformat(), heute=heute(), invoice=obj)
        except BezahltAmFehler as exc:
            raise InvoiceStateError(str(exc)) from exc
    elif old_ba is not None and new_ba != old_ba:
        raise InvoiceStateError(
            "bezahlt_am (Zahlungsdatum) ist nach dem Setzen unveränderlich "
            "(GoBD) — weder Löschen noch Umdatieren erlaubt."
        )
    if old_ba is None and new_ba is not None:
        new_status = (
            status_hist.added[0]
            if status_hist.has_changes() and status_hist.added
            else None
        )
        if not (old_status == "issued" and new_status == "paid"):
            raise InvoiceStateError(
                "bezahlt_am darf nur beim Statuswechsel issued → paid gesetzt werden."
            )


def _pruefe_auftragsschluessel_und_inhalt(obj, old_status) -> None:
    # Auftragsschluessel-Sperre (Festlegung 12): Nach dem Finalisieren darf
    # auftragsschluessel_offen nur GELEERT werden (Wert → NULL). Setzen
    # wuerde einen bereits freigegebenen Beleg wieder sperren — Verwerfen
    # gibt es dann nicht mehr, der Schluessel bliebe fuer immer blockiert —,
    # und Aendern wuerde einen zweiten Beleg zum selben Auftrag erlauben,
    # nachdem der erste bereits gilt. Der Unique-Index schluege im zweiten
    # Fall trotzdem zu, aber mit HTTP 500 statt einer Meldung. Vor dem
    # Finalisieren bleibt alles erlaubt: Verwerfen und Zurueckholen
    # brauchen freie Hand. (Wie bezahlt_am in MUTABLE_AFTER_FINALIZE, damit
    # das Leeren — Storno-Finalisierung des Originals, manuelles Stornieren
    # — nicht an der allgemeinen Sperre scheitert.)
    ao_hist = get_history(obj, "auftragsschluessel_offen")
    if ao_hist.has_changes() and old_status in FINALIZED:
        # get_history liefert das Leeren (Wert → NULL) als added=[None];
        # verboten ist jeder NEUE Wert, erlaubt ist nur None.
        neuer_wert = ao_hist.added[0] if ao_hist.added else None
        if neuer_wert is not None:
            raise InvoiceStateError(
                "auftragsschluessel_offen darf nach dem Finalisieren nur geleert "
                "werden — Setzen oder Aendern sperrt einen Auftragsschluessel, "
                "der schon freigegeben oder von einem anderen Beleg belegt ist."
            )

    # Inhalt einer finalisierten Rechnung ist unveränderlich
    if old_status in FINALIZED:
        for col_attr in obj.__mapper__.column_attrs:
            key = col_attr.key
            if key in MUTABLE_AFTER_FINALIZE:
                continue
            if get_history(obj, key).has_changes():
                raise InvoiceStateError(
                    f"Finalisierte Rechnung ({old_status}) ist unveränderlich (GoBD) — "
                    f"Feld {key!r} darf nicht geändert werden. Korrektur nur per Storno."
                )


def _pruefe_rechnung_aenderung(session, obj) -> None:
    old_status = sperrkern.vorstatus_ermitteln(
        session, obj, Invoice, InvoiceStateError, "Rechnung",
    )
    status_hist = get_history(obj, "status")
    _pruefe_statusuebergang(session, obj, old_status, status_hist)

    # Versand- und Zustellvermerke sind forward-only (#98 P0.3): None →
    # Zeitpunkt ist erlaubt (der Versand selbst), aber ein einmal
    # gesetzter Wert darf nicht mehr geleert oder umdatiert werden —
    # sonst ließe sich der Versand nachträglich verleugnen. (Beide bleiben
    # in MUTABLE_AFTER_FINALIZE, damit das erstmalige Setzen an
    # issued/paid weiter durchgeht.) datev_sent_at ist ab der Entkopplung
    # (Bauschritt 5a) der Vermerk „erstmals an die Buchhaltung",
    # kunde_zugestellt_am der Vermerk „erstmals beim Kunden" — beide
    # nach demselben Muster, denn beide sind Nachweise.
    sperrkern.pruefe_forward_only(
        session, obj, "datev_sent_at", "datev_sent_at (Versandnachweis)",
        Invoice, InvoiceStateError,
    )
    sperrkern.pruefe_forward_only(
        session, obj, "kunde_zugestellt_am", "kunde_zugestellt_am (Zustellnachweis)",
        Invoice, InvoiceStateError,
    )
    _pruefe_bezahlt_am(session, obj, old_status, status_hist)
    _pruefe_auftragsschluessel_und_inhalt(obj, old_status)


def _before_flush(session: Session, flush_context, instances) -> None:
    # 0. In dieser Transaktion neu erzeugte Rechnungen merken (als Objekte, damit
    #    ihre – erst beim Flush vergebene – UUID gelesen werden kann). Ihre Befüllung
    #    über mehrere Flushes hinweg ist Erstellung, kein nachträglicher Eingriff.
    new_invoices: set = session.info.setdefault(_NEW_KEY, set())
    for obj in session.new:
        if isinstance(obj, Invoice):
            new_invoices.add(obj)

    # 1. Hard-Delete von Rechnungen ist IMMER verboten (GoBD, §14b UStG)
    for obj in session.deleted:
        if isinstance(obj, Invoice):
            raise InvoiceStateError(
                "Rechnungen dürfen nicht gelöscht werden (GoBD) — "
                "Status 'cancelled' setzen oder Storno erzeugen."
            )

    # 2. Änderungen an bestehenden Rechnungen prüfen
    for obj in session.dirty:
        if not isinstance(obj, Invoice):
            continue
        if obj in new_invoices:
            # Erst in dieser (noch nicht committeten) Transaktion angelegt → Teil der
            # Erstellung. Unveränderlichkeit greift erst ab dem nächsten Commit.
            continue
        if not session.is_modified(obj, include_collections=False):
            continue
        _pruefe_rechnung_aenderung(session, obj)

    # 3. Positionen finalisierter Rechnungen sind ebenfalls unveränderlich —
    #    Ändern (dirty), Löschen (deleted) und Nachschieben (new) sind verboten.
    for obj in session.dirty:
        if isinstance(obj, InvoiceItem) and session.is_modified(obj, include_collections=False):
            _guard_item(session, obj, new_invoices)
    for obj in session.deleted:
        if isinstance(obj, InvoiceItem):
            _guard_item(session, obj, new_invoices)
    for obj in session.new:
        if isinstance(obj, InvoiceItem):
            _guard_item(session, obj, new_invoices)


def register_invoice_guard() -> None:
    """Guard global an die Session-Klasse hängen. Idempotent."""
    global _registered
    if _registered:
        return
    event.listen(Session, "before_flush", _before_flush)
    event.listen(Session, "after_commit", _clear_new_this_txn)
    event.listen(Session, "after_rollback", _clear_new_this_txn)
    _registered = True


def _clear_new_this_txn(session: Session) -> None:
    sperrkern.clear_new_this_txn(session, _NEW_KEY)
