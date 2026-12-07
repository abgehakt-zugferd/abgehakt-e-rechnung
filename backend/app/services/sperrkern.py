"""Gemeinsamer GoBD-Sperrkern fuer Rechnung und Aufstellung.

Vorstatus, Parent-Status (geladener Parent vor Flush), forward-only-Vermerke
und das Aufraeumen der Neu-Merker: eine Implementierung je Anforderung,
parametrisiert ueber Modell, Fehlerklasse und Belegbezeichnung.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import get_history


def vorstatus_ermitteln(session: Session, obj, model, error_cls, belegbezeichnung: str) -> str:
    """Status VOR dem Flush ermitteln (robust gegen (un)geladene Attribute)."""
    hist = get_history(obj, "status")
    if hist.deleted:
        return hist.deleted[0]
    if not hist.has_changes():
        return obj.status
    # Status geändert, aber kein Vorwert in der History (Attribut war nie geladen)
    # → aus der DB nachladen; fail-closed, wenn das nicht gelingt.
    prev = session.execute(
        select(model.__table__.c.status).where(model.__table__.c.id == obj.id)
    ).scalar()
    if prev is None:
        raise error_cls(
            f"Vorheriger Status von {belegbezeichnung} {obj.id} konnte nicht ermittelt "
            "werden — Flush abgebrochen (GoBD-Guard)."
        )
    return prev


def parent_status(
    session: Session,
    kind,
    neue: set,
    *,
    parent_attr: str,
    fk_attr: str,
    model,
) -> str | None:
    """Committeten Status des zugehoerigen Belegs, oder None, wenn das Kind zu
    einem in DIESER Transaktion neu erzeugten Beleg gehoert (dann ist die Anlage
    Teil der Erstellung und der Guard greift nicht).

    Erst das Parent-OBJEKT fragen: Fuer ein in diesem Flush NEU angehaengtes
    Kind (`kind.parent = beleg` bzw. Collection-Append mit back_populates) ist
    der FK vor dem Flush oft noch None; er wird erst beim Assemblieren gesetzt.
    Der Status steht trotzdem am schon geladenen Parent.

    Zeigen geladene Beziehung und FK auf verschiedene Belege (Umhaengen per
    Collection, #120), zaehlt der FK: er traegt noch den Alt-Parent, dessen
    Finalisierung die Sperre ausloest, waehrend die Beziehung schon auf dem
    neuen Parent steht und get_history(fk) leer sein kann.
    """
    parent = kind.__dict__.get(parent_attr)
    pid = getattr(kind, fk_attr)
    if parent is not None:
        if parent in neue:
            return None
        if (
            pid is not None
            and getattr(parent, "id", None) is not None
            and pid != parent.id
        ):
            return session.execute(
                select(model.__table__.c.status).where(model.__table__.c.id == pid)
            ).scalar()
        return parent.status
    # Parent nicht im Objekt geladen: FK gegen DB lesen; ein in DIESEN
    # Flush noch nicht geschriebener neuer Beleg hat dort noch keine Zeile.
    if pid is None or pid in {p.id for p in neue if p.id is not None}:
        return None
    return session.execute(
        select(model.__table__.c.status).where(model.__table__.c.id == pid)
    ).scalar()


def pruefe_forward_only(
    session: Session, obj, attr: str, label: str, model, error_cls,
) -> None:
    """Einmal setzen, nie aendern: das Muster der Versand-/Zustellvermerke.

    Vorwert robust ermitteln: nach Commit ist das Attribut expired, die
    History-`deleted` also leer; dann aus der DB nachladen (wie beim Status).
    """
    hist = get_history(obj, attr)
    if not hist.has_changes():
        return
    alt = hist.deleted[0] if hist.deleted else session.execute(
        select(getattr(model.__table__.c, attr))
        .where(model.__table__.c.id == obj.id)
    ).scalar()
    neu = hist.added[0] if hist.added else None
    if alt is not None and neu != alt:
        raise error_cls(
            f"{label} ist nach dem Setzen unveränderlich (GoBD) "
            "— weder Löschen noch Umdatieren erlaubt."
        )


def clear_new_this_txn(session: Session, key: str) -> None:
    """Nach Commit/Rollback ist die Transaktion vorbei: die „neu erzeugt"-Ausnahme
    darf NICHT in die naechste Transaktion durchsickern (sonst liesse sich ein dann
    committeter Beleg weiter veraendern)."""
    session.info.pop(key, None)
