"""Belegsprache der Rechnung nur de oder en

Revision ID: 037
Revises: 036
Create Date: 2026-12-10

invoices.document_language ist seit Migration 015 NOT NULL mit Default 'de',
aber ohne Wertevorrat. Die Migration aendert keine Daten. NOT VALID wie 035/036:
der Bestand wird nicht geprueft, damit das Upgrade nie an einer alten Zeile einer
fremden Installation scheitert; neue und geaenderte Zeilen gelten sofort. Bestand
pruefen und die Bindung vollenden:
  SELECT document_language, count(*) FROM invoices
   WHERE document_language NOT IN ('de', 'en') GROUP BY 1;
  ALTER TABLE invoices VALIDATE CONSTRAINT ck_invoices_document_language_wertevorrat;
"""
from typing import Sequence, Union

from alembic import op

revision: str = "037"
down_revision: Union[str, None] = "036"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE invoices ADD CONSTRAINT ck_invoices_document_language_wertevorrat "
               "CHECK (document_language IN ('de', 'en')) NOT VALID")


def downgrade() -> None:
    op.execute("ALTER TABLE invoices DROP CONSTRAINT ck_invoices_document_language_wertevorrat")
