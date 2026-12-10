"""Migration 037: CHECK gegen fremde Belegsprache an invoices."""
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
import pytest

from tests.test_migrationskette import migrationsdatenbank  # noqa: F401

CHECK_NAME = "ck_invoices_document_language_wertevorrat"


def test_document_language_wertevorrat_nach_upgrade_head(migrationsdatenbank):
    """Migration 037: CHECK greift ohne Anwendung (wie 035/036 fuer Land)."""
    url, _ = migrationsdatenbank
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            checks = {
                zeile[0]
                for zeile in conn.execute(text(
                    "SELECT conname FROM pg_constraint "
                    "WHERE conrelid = 'invoices'::regclass AND contype = 'c'"
                ))
            }
        assert CHECK_NAME in checks
        with pytest.raises(IntegrityError):
            with engine.connect() as conn:
                conn.execute(text(
                    "INSERT INTO invoices (invoice_number, issue_date, "
                    "payment_terms, document_language) "
                    "VALUES ('RE-LANG-1', '2026-01-05', 'Hinweis', 'fr')"
                ))
                conn.commit()
        with engine.connect() as conn:
            conn.execute(text(
                "INSERT INTO invoices (invoice_number, issue_date, "
                "payment_terms, document_language) "
                "VALUES ('RE-LANG-2', '2026-01-05', 'Hinweis', 'en')"
            ))
            conn.commit()
    finally:
        engine.dispose()
