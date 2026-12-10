"""Belegsprache der Rechnung nur de oder en

Revision ID: 037
Revises: 036
Create Date: 2026-12-10

invoices.document_language ist seit Migration 015 NOT NULL mit Default 'de',
aber ohne Wertevorrat. Live nur de und en; die Migration aendert keine Daten.
Vorbild: ck_customers_belegsprache_vorgabe_wertevorrat (025).
"""
from typing import Sequence, Union

from alembic import op

revision: str = "037"
down_revision: Union[str, None] = "036"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_invoices_document_language_wertevorrat",
        "invoices",
        "document_language IN ('de', 'en')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_invoices_document_language_wertevorrat",
        "invoices",
        type_="check",
    )
