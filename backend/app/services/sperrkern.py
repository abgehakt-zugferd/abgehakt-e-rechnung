"""Gemeinsamer GoBD-Sperrkern fuer Rechnung und Aufstellung.

Vorstatus, beteiligte Parent-Status (geladenes Ziel, FK, Vorgaenger),
forward-only-Vermerke und das Aufraeumen der Neu-Merker: eine Implementierung
je Anforderung, parametrisiert ueber Modell, Fehlerklasse und Belegbezeichnung.

Belegweite Regeln (Inhalt, Statusuebergang, Hard-Delete, Listener): sperrkern_beleg.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import get_history


def _wert_in_db(session: Session, model, beleg_id, spalte: str):
    """Eine Spalte eines Belegs aus der Datenbank (eine Stelle fuer alle Lookups)."""
    return session.execute(
        select(getattr(model.__table__.c, spalte)).where(model.__table__.c.id == beleg_id)
    ).scalar()


def vorwert(session: Session, obj, attr: str, model):
    """Vorwert aus History-`deleted`, sonst aus der DB (Stand vor diesem Flush)."""
    hist = get_history(obj, attr)
    if hist.deleted:
        return hist.deleted[0]
    return _wert_in_db(session, model, obj.id, attr)


def vorstatus_ermitteln(session: Session, obj, art) -> str:
    """Status VOR dem Flush ermitteln (robust gegen (un)geladene Attribute).

    `art` traegt model, error_cls und bezeichnung (Belegart); hier absichtlich
    ohne Import von sperrkern_beleg, sonst Ladezirkel.
    """
    hist = get_history(obj, "status")
    if not hist.has_changes():
        return obj.status
    # Status geändert: Vorwert aus History oder DB; fail-closed, wenn das nicht gelingt.
    prev = vorwert(session, obj, "status", art.model)
    if prev is None:
        raise art.error_cls(
            f"Vorheriger Status von {art.bezeichnung} {obj.id} konnte nicht ermittelt "
            "werden — Flush abgebrochen (GoBD-Guard)."
        )
    return prev

def _status_wenn_bekannt(session: Session, model, beleg_id, neue_ids: set) -> str | None:
    if beleg_id is None or beleg_id in neue_ids:
        return None
    return _wert_in_db(session, model, beleg_id, "status")


def _vorgaenger_status(session: Session, kind, fk_attr: str, model) -> str | None:
    """Vorgaenger: DB-Zeile des Kinds zeigt vor dem Flush noch den alten FK."""
    if getattr(kind, "id", None) is None or not get_history(kind, fk_attr).has_changes():
        return None
    kind_t = type(kind).__table__
    parent_t = model.__table__
    fk_col = getattr(kind_t.c, fk_attr)
    return session.execute(
        select(parent_t.c.status)
        .join(kind_t, fk_col == parent_t.c.id)
        .where(kind_t.c.id == kind.id)
    ).scalar()


def beteiligte_status(
    session: Session,
    kind,
    neue: set,
    *,
    parent_attr: str,
    fk_attr: str,
    model,
) -> set[str]:
    """Status aller Belege, die an dieser Kind-Aenderung beteiligt sind.

    Gesperrt sobald irgendeiner finalisiert ist: geladener Parent (Ziel),
    aktueller FK-Beleg, Vorgaenger aus der DB-Zeile des Kinds. In DIESER
    Transaktion neu erzeugte Belege werden ausgelassen (Storno-Erstellung).

    `item.invoice_id` traegt nach einer Aenderung schon den neuen Wert (#120).
    Der alte wird aus der Datenbank gelesen, nicht aus der History: die ist leer,
    wenn das Attribut vor dem Setzen nie geladen war. Zeigen geladene Beziehung
    und FK auf verschiedene Belege (Umhaengen per Collection), zaehlen beide.
    """
    statuses: set[str] = set()
    parent = kind.__dict__.get(parent_attr)
    pid = getattr(kind, fk_attr)
    neue_ids = {p.id for p in neue if p.id is not None}

    # Geladener Parent (Ziel): Status aus dem Stand vor diesem Flush, nicht
    # der im Speicher. Wird der Beleg im selben Flush finalisiert (draft ->
    # issued), gehoeren Positionsaenderungen noch zur Erstellung; der Speicher
    # zeigte schon den neuen Status und sperrte faelschlich (Storno finalisieren).
    if parent is not None and parent not in neue:
        st = _status_wenn_bekannt(session, model, getattr(parent, "id", None), set())
        if st is not None:
            statuses.add(st)

    st = _status_wenn_bekannt(session, model, pid, neue_ids)
    if st is not None:
        statuses.add(st)

    alt = _vorgaenger_status(session, kind, fk_attr, model)
    if alt is not None:
        statuses.add(alt)

    return statuses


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
    alt = vorwert(session, obj, attr, model)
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
