"""USt-Fehler beim Kunden-Bearbeiten: keine Dirty-Stammdaten, Eingabe bleibt (322-1, 322-2).

Naht: POST /customers/{id}/bearbeiten bei abgelehntem Landesformat.

Messweg 322-1: pg_session hat autoflush=False. expire_all/refresh wuerde den
DB-Altstand laden und den Bug maskieren (Zuweisungen haengen nur dirty in der
gemeinsamen Test-Sitzung). Deshalb: Name und is_modified am Identitaetsobjekt
nach dem Request, ohne expire.
"""
import re

from tests.factories import orm_customer
from tests.probe_daten import UST_DE_PROBE
from tests.test_vies_speichert_zuerst import _kundenformular

NAME_ALT = "Probe Kunde GmbH"
NAME_NEU = "Probe Kunde Neu GmbH"
UST_FALSCH = "DE" + "12345678"
HINWEIS = "entspricht nicht dem Format"


def _kunde(pg_session):
    k = orm_customer(
        customer_number="K-322",
        name=NAME_ALT,
        country="DE",
        vat_id=UST_DE_PROBE,
    )
    pg_session.add(k)
    pg_session.commit()
    pg_session.refresh(k)
    return k


def _post_ust_fehler(client, kunde):
    return client.post(
        f"/customers/{kunde.id}/bearbeiten",
        data=_kundenformular(
            customer_number=kunde.customer_number,
            name=NAME_NEU,
            country="DE",
            city="Berlin",
            zip_code="10115",
            address_line1="Weg 1",
            vat_id=UST_FALSCH,
        ),
    )


def _vat_id_feld(html: str) -> str:
    m = re.search(r'<input[^>]*name="vat_id"[^>]*>', html)
    assert m, "Eingabefeld vat_id fehlt"
    wert = re.search(r'value="([^"]*)"', m.group(0))
    assert wert, "value-Attribut an vat_id fehlt"
    return wert.group(1)


def test_ust_fehler_laesst_stammdaten_unveraendert(client, pg_session):
    """322-1: abgelehnte USt-IdNr. darf den Kunden nicht dirty setzen."""
    kunde = _kunde(pg_session)
    r = _post_ust_fehler(client, kunde)
    assert r.status_code == 200
    assert HINWEIS in r.text
    assert kunde.name == NAME_ALT
    assert not pg_session.is_modified(kunde)
    assert kunde not in pg_session.dirty


def test_ust_fehler_zeigt_eingegebene_vat_id(client, pg_session):
    """322-2: Formularfeld vat_id behält die abgelehnte Eingabe."""
    kunde = _kunde(pg_session)
    r = _post_ust_fehler(client, kunde)
    assert r.status_code == 200
    assert HINWEIS in r.text
    assert _vat_id_feld(r.text) == UST_FALSCH
