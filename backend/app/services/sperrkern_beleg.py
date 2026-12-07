"""Belegweite GoBD-Sperren: Inhalt, Statusuebergang, Hard-Delete, Kinder, Listener.

Eine Implementierung je Anforderung, parametrisiert ueber Belegart.
Belegartspezifische Regeln (bezahlt_am, Storno, unbedingtes Anlagen-Loeschverbot)
bleiben in den Guards.

Kein Re-Export aus sperrkern.py: dieses Modul importiert clear_new_this_txn
und beteiligte_status von dort; ein Rueckimport in sperrkern waere ein Zirkel.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import AbstractSet, Callable, Mapping

from sqlalchemy import event
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import get_history

from app.services import sperrkern
from app.services.sperrkern import clear_new_this_txn


@dataclass(frozen=True)
class Belegart:
    """Beschreibung einer beleggebundenen Sperre (Rechnung oder Aufstellung)."""

    model: type
    error_cls: type[Exception]
    bezeichnung: str  # Singular in Inhaltssperre: "Rechnung"
    bezeichnung_plural: str  # Hard-Delete: "Rechnungen"
    finalized: frozenset[str]
    mutable_after_finalize: frozenset[str]
    allowed_transitions: Mapping[str, AbstractSet[str]]
    new_key: str
    loesch_hinweis: str


def pruefe_statusuebergang(old_status: str, status_hist, art: Belegart) -> str | None:
    """Erlaubte Uebergaenge; liefert den neuen Status oder None ohne Wechsel."""
    if not status_hist.has_changes():
        return None
    new_status = status_hist.added[0] if status_hist.added else None
    if new_status not in art.allowed_transitions.get(old_status, set()):
        raise art.error_cls(
            f"Illegaler Statusübergang {old_status!r} → {new_status!r}."
        )
    return new_status


def pruefe_inhalt(obj, old_status: str, art: Belegart) -> None:
    """Inhaltssperre finalisierter Belege inkl. auftragsschluessel_offen nur leeren."""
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
    if ao_hist.has_changes() and old_status in art.finalized:
        # get_history liefert das Leeren (Wert → NULL) als added=[None];
        # verboten ist jeder NEUE Wert, erlaubt ist nur None.
        neuer_wert = ao_hist.added[0] if ao_hist.added else None
        if neuer_wert is not None:
            raise art.error_cls(
                "auftragsschluessel_offen darf nach dem Finalisieren nur geleert "
                "werden — Setzen oder Aendern sperrt einen Auftragsschluessel, "
                "der schon freigegeben oder von einem anderen Beleg belegt ist."
            )

    if old_status in art.finalized:
        for col_attr in obj.__mapper__.column_attrs:
            key = col_attr.key
            if key in art.mutable_after_finalize:
                continue
            if get_history(obj, key).has_changes():
                raise art.error_cls(
                    f"Finalisierte {art.bezeichnung} ({old_status}) ist unveränderlich "
                    f"(GoBD) — Feld {key!r} darf nicht geändert werden. "
                    "Korrektur nur per Storno."
                )


def pruefe_hard_delete(session: Session, art: Belegart) -> None:
    """Hard-Delete des Belegs ist IMMER verboten (GoBD)."""
    for obj in session.deleted:
        if isinstance(obj, art.model):
            raise art.error_cls(
                f"{art.bezeichnung_plural} dürfen nicht gelöscht werden (GoBD) — "
                f"{art.loesch_hinweis}"
            )


def merke_neue(session: Session, art: Belegart) -> set:
    """In dieser Transaktion neu erzeugte Belege merken (Objekte, nicht nur id)."""
    neue: set = session.info.setdefault(art.new_key, set())
    for obj in session.new:
        if isinstance(obj, art.model):
            neue.add(obj)
    return neue


def pruefe_dirty_belege(
    session: Session, art: Belegart, pruefe_aenderung: Callable,
) -> None:
    """Aenderungen an bestehenden (nicht in dieser Txn neuen) Belegen pruefen."""
    neue = session.info.get(art.new_key, set())
    for obj in session.dirty:
        if not isinstance(obj, art.model) or obj in neue:
            continue
        if not session.is_modified(obj, include_collections=False):
            continue
        pruefe_aenderung(session, obj)


def pruefe_kinder(
    session: Session,
    art: Belegart,
    kind_model: type,
    *,
    parent_attr: str,
    fk_attr: str,
    meldung: str,
    auch_deleted: bool = True,
) -> None:
    """Kinder finalisierter Belege: dirty/new; deleted nur wenn auch_deleted.

    Anlagen: Loeschen ist IMMER verboten (Guard Punkt 1) — dort auch_deleted=False.
    Positionen: Loeschen nur bei finalisiertem Parent verboten — Default True.
    """
    neue = session.info.get(art.new_key, set())

    def _sperre(kind) -> None:
        if sperrkern.beteiligte_status(
            session, kind, neue,
            parent_attr=parent_attr, fk_attr=fk_attr, model=art.model,
        ) & art.finalized:
            raise art.error_cls(meldung)

    for obj in session.dirty:
        if isinstance(obj, kind_model) and session.is_modified(
            obj, include_collections=False,
        ):
            _sperre(obj)
    for obj in session.new:
        if isinstance(obj, kind_model):
            _sperre(obj)
    if auch_deleted:
        for obj in session.deleted:
            if isinstance(obj, kind_model):
                _sperre(obj)


def register_beleg_guard(before_flush, new_key: str, state: dict) -> None:
    """Guard global an die Session-Klasse haengen. Idempotent ueber state['ok']."""
    if state.get("ok"):
        return

    def _clear(session: Session) -> None:
        clear_new_this_txn(session, new_key)

    event.listen(Session, "before_flush", before_flush)
    event.listen(Session, "after_commit", _clear)
    event.listen(Session, "after_rollback", _clear)
    state["ok"] = True
