"""CHECK-Wertevorrat fuer invoices.document_language (de|en), analog Kunden.

create_all in der Test-DB kommt aus dem Modell; ohne CheckConstraint dort
greift der Waechter bei pg_session nicht. alembic check vergleicht beides.
"""
from datetime import date
from decimal import Decimal
import uuid

import pytest
from sqlalchemy import CheckConstraint
from sqlalchemy.exc import IntegrityError

from app.models.customer import Customer
from app.models.invoice import Invoice

CHECK_NAME = "ck_invoices_document_language_wertevorrat"


def _kunde(pg_session):
    kunde = Customer(
        customer_number=f"K-{uuid.uuid4().hex[:8]}",
        name="Probe Kunde GmbH",
        address_line1="Weg 1",
        zip_code="80331",
        city="Muenchen",
        country="DE",
    )
    pg_session.add(kunde)
    pg_session.flush()
    return kunde


def _entwurf(kunde, *, document_language="de"):
    return Invoice(
        invoice_number=f"RE-2026-{uuid.uuid4().hex[:6]}",
        customer_id=kunde.id,
        issue_date=date(2026, 7, 8),
        due_date=date(2026, 7, 22),
        currency="EUR",
        status="draft",
        net_total=Decimal("1"),
        tax_total=Decimal("0"),
        gross_total=Decimal("1"),
        document_language=document_language,
    )


def test_modell_kennt_den_wertevorrat_check():
    """Quelle fuer create_all und alembic check; sonst Drift wie bei Indizes."""
    namen = {
        c.name
        for c in Invoice.__table__.constraints
        if isinstance(c, CheckConstraint) and c.name
    }
    assert CHECK_NAME in namen, sorted(namen)


@pytest.mark.parametrize("sprache", ["de", "en"])
def test_document_language_de_und_en_sind_zulaessig(pg_session, sprache):
    kunde = _kunde(pg_session)
    pg_session.add(_entwurf(kunde, document_language=sprache))
    pg_session.flush()


@pytest.mark.parametrize("sprache", ["", "fr"])
def test_document_language_leer_oder_fremd_scheitert_beim_insert(pg_session, sprache):
    kunde = _kunde(pg_session)
    pg_session.add(_entwurf(kunde, document_language=sprache))
    with pytest.raises(IntegrityError, match=CHECK_NAME):
        pg_session.flush()
    pg_session.rollback()


@pytest.mark.parametrize("sprache", ["", "fr"])
def test_document_language_leer_oder_fremd_scheitert_beim_update(pg_session, sprache):
    kunde = _kunde(pg_session)
    entwurf = _entwurf(kunde, document_language="de")
    pg_session.add(entwurf)
    pg_session.flush()

    entwurf.document_language = sprache
    with pytest.raises(IntegrityError, match=CHECK_NAME):
        pg_session.flush()
    pg_session.rollback()
