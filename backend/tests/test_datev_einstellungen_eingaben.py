"""DATEV-Einstellungen: Eingaben und Feldfehler bei Ablehnung (#343).

Naht: POST /settings/datev und GET /settings/ (TestClient, pg_session).
Bei ungueltiger CC bleiben beide Feldeingaben im HTML, Status 400, DB unveraendert.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app
from app.models.app_config import AppConfig
from app.services import empfaenger
from tests.helpers.formular_html import assert_feldfehler, input_value


def teardown_function():
    app.dependency_overrides.clear()


def _client(pg_session):
    app.dependency_overrides[get_db] = lambda: pg_session
    return TestClient(app, follow_redirects=False)


def _config(pg_session, **werte):
    cfg = pg_session.query(AppConfig).filter(AppConfig.id == 1).first()
    if not cfg:
        cfg = AppConfig(id=1)
        pg_session.add(cfg)
    for k, v in werte.items():
        setattr(cfg, k, v)
    pg_session.commit()
    return cfg


def test_ungueltige_cc_behaelt_beide_eingaben_und_lehnt_mit_400_ab(pg_session):
    _config(
        pg_session,
        datev_bcc_email="alt-datev@example.de",
        invoice_cc_email="ablage@example.de",
    )
    datev_neu = "neu-datev@example.de"
    cc_ungueltig = "ohne-at-zeichen"
    meldung = empfaenger.pruefe(cc_ungueltig)
    assert meldung is not None

    r = _client(pg_session).post("/settings/datev", data={
        "datev_bcc_email": datev_neu,
        "invoice_cc_email": cc_ungueltig,
    })

    assert r.status_code == 400
    assert f'value="{datev_neu}"' in r.text
    assert f'value="{cc_ungueltig}"' in r.text
    assert input_value(r.text, "datev_bcc_email") == datev_neu
    assert input_value(r.text, "invoice_cc_email") == cc_ungueltig
    assert_feldfehler(r.text, "invoice_cc_email", meldung)
    # Zusammenfassung oben mit Sprunglink zum Feld, wie bei den anderen Masken.
    assert 'href="#invoice_cc_email"' in r.text

    pg_session.expire_all()
    cfg = pg_session.query(AppConfig).filter(AppConfig.id == 1).first()
    assert cfg.datev_bcc_email == "alt-datev@example.de"
    assert cfg.invoice_cc_email == "ablage@example.de"


def test_gueltige_datev_eingaben_werden_gespeichert(pg_session):
    _config(
        pg_session,
        datev_bcc_email="alt-datev@example.de",
        invoice_cc_email="alt-ablage@example.de",
    )
    r = _client(pg_session).post("/settings/datev", data={
        "datev_bcc_email": "datev@example.de",
        "invoice_cc_email": "ablage@example.de",
    })
    assert r.status_code == 303
    assert r.headers["location"] == "/settings?saved=true"
    pg_session.expire_all()
    cfg = pg_session.query(AppConfig).filter(AppConfig.id == 1).first()
    assert cfg.datev_bcc_email == "datev@example.de"
    assert cfg.invoice_cc_email == "ablage@example.de"


def test_get_settings_belegt_datev_felder_aus_bestand(pg_session):
    _config(
        pg_session,
        datev_bcc_email="datev@example.de",
        invoice_cc_email="ablage@example.de",
    )
    r = _client(pg_session).get("/settings/")
    assert r.status_code == 200
    assert input_value(r.text, "datev_bcc_email") == "datev@example.de"
    assert input_value(r.text, "invoice_cc_email") == "ablage@example.de"
