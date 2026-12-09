from datetime import datetime
from decimal import Decimal
from sqlalchemy import CheckConstraint, String, Boolean, DateTime, Integer, Numeric, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

# Vorgabe Rechnungspräfix; invoice_number re-exportiert denselben Namen.
DEFAULT_INVOICE_PREFIX = "RE"

# GmbH-Planungswerte fuer Spalten-default und steuerruecklage (eine Quelle).
DEFAULT_KST_PERCENT = Decimal("15.00")
DEFAULT_SOLI_AUF_KST_PERCENT = Decimal("5.50")
DEFAULT_GEWERBE_HEBESATZ = 400


class Company(Base):
    __tablename__ = "company"
    __table_args__ = (
        # Identisch zu Migration 036 (alembic check); NOT VALID dort, weil Altzeilen möglich sind.
        CheckConstraint("country <> ''", name="ck_company_country_nicht_leer"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    # KEINE Defaults auf den Firmenfeldern (#99 §4.1): sie ließen eine frische
    # Installation fremde Firmendaten tragen, ohne dass jemand etwas eingab —
    # und die Werte landeten von dort in PDF, ZUGFeRD-XML und Mailtext.
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line1: Mapped[str] = mapped_column(String(255), nullable=False)
    address_line2: Mapped[str | None] = mapped_column(String(255))
    zip_code: Mapped[str] = mapped_column(String(20), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    # `server_default` zusätzlich zu `default`: die Singleton-Zeile entsteht in der
    # Migration per rohem INSERT, der nur die Identitätsfelder setzt. Ohne den
    # DB-seitigen Wert scheitert er an NOT NULL. Gilt für alle folgenden
    # Nicht-Identitätsfelder.
    country: Mapped[str] = mapped_column(String(2), nullable=False, default="DE", server_default="DE")
    tax_number: Mapped[str | None] = mapped_column(String(50))
    vat_id: Mapped[str | None] = mapped_column(String(20))
    vat_id_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    vat_id_check_valid: Mapped[bool | None] = mapped_column(Boolean)
    vat_id_vies_name: Mapped[str | None] = mapped_column(String(500))
    vat_id_name_match: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))
    # BT-41, der Ansprechpartner auf der Rechnung (#153). Leer erlaubt: dann steht
    # der Firmenname dort. Ein leeres Element wäre ein Schemafehler, ein fehlender
    # Ansprechpartner ist dagegen nur eine fehlende Angabe.
    contact_name: Mapped[str | None] = mapped_column(String(255))
    # Pflichtangaben auf Geschäftsbriefen (§ 35a GmbHG, § 80 AktG, §§ 37a, 125a HGB).
    # Welche davon eine Rechtsform verlangt, steht allein in services/pflichtangaben.py.
    # `rechtsform` NULL heißt: nie gewählt, und dann wird nicht gestellt.
    rechtsform: Mapped[str | None] = mapped_column(String(20))
    # Satzungssitz; leer heißt: Ort der Geschäftsanschrift.
    sitz: Mapped[str | None] = mapped_column(String(100))
    registergericht: Mapped[str | None] = mapped_column(String(100))
    registernummer: Mapped[str | None] = mapped_column(String(50))
    # Geschäftsführung, Vorstand oder Inhaber, so wie sie gedruckt werden sollen.
    vertretung: Mapped[str | None] = mapped_column(String(500))
    aufsichtsrat_vorsitz: Mapped[str | None] = mapped_column(String(255))
    bank_iban: Mapped[str | None] = mapped_column(String(34))
    bank_bic: Mapped[str | None] = mapped_column(String(11))
    bank_name: Mapped[str | None] = mapped_column(String(100))
    invoice_prefix: Mapped[str] = mapped_column(
        String(20), nullable=False,
        default=DEFAULT_INVOICE_PREFIX, server_default=DEFAULT_INVOICE_PREFIX,
    )
    invoice_year_in_number: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    invoice_counter: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # Nummernkreis der Abrechnungsaufstellung (Bauschritt 7a, Entscheidung 8):
    # eigener Praefix, eigener Zaehler, dieselbe lueckenlose Logik wie oben
    # (services/invoice_number.py). server_default, weil die Firmenzeile
    # ausserhalb des ORM entsteht (Migration, conftest) und NOT NULL gilt —
    # die Vorgabe 'AA-' ist die Antwort der Software auf den ersten Start,
    # keine Ansicht des Nutzers. Die Jahreszahl in der Nummer regelt bewusst
    # invoice_year_in_number mit: Das ist EIN Stil der Firma, keine Angabe
    # je Belegart.
    aufstellung_prefix: Mapped[str] = mapped_column(
        String(20), nullable=False, default="AA-", server_default="AA-"
    )
    aufstellung_counter: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    payment_terms_default: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        default="Zahlbar innerhalb von 14 Tagen nach Rechnungseingang ohne Abzug.",
        server_default="Zahlbar innerhalb von 14 Tagen nach Rechnungseingang ohne Abzug.",
    )
    # Englische Vorgabe fuer Zahlungsbedingungen (docs/specs/belegsprache.md).
    # Bestand bleibt leer; die Migration erfindet keinen Vertragstext. Pflicht
    # erst beim Speichern der Einstellungen und vor englischen Belegen.
    payment_terms_default_en: Mapped[str | None] = mapped_column(String(500))
    # Pauschale GmbH-Ruecklage fuer Kennzahl „Geschaetzte Steuerabgaben“ (Uebersicht).
    kst_satz_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False,
        default=DEFAULT_KST_PERCENT, server_default=str(DEFAULT_KST_PERCENT),
    )
    soli_auf_kst_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False,
        default=DEFAULT_SOLI_AUF_KST_PERCENT,
        server_default=str(DEFAULT_SOLI_AUF_KST_PERCENT),
    )
    gewerbe_hebesatz: Mapped[int] = mapped_column(
        Integer, nullable=False,
        default=DEFAULT_GEWERBE_HEBESATZ,
        server_default=str(DEFAULT_GEWERBE_HEBESATZ),
    )
    # Ersteinrichtung abgeschlossen — ein Zustand, keine Heuristik auf Feldinhalten
    # (#99 §4.0). NULL heißt: die Nutzerin war noch nie im Einrichtungsschritt.
    setup_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
