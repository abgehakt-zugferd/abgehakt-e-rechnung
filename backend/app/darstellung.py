"""Wie Zahlen für Menschen geschrieben werden — genau einmal, für alle Wege.

Diese Regeln standen vorher doppelt im Programm: ausformuliert im
PDF-Generator (richtig) und als `{{ "%.2f"|format(...) }}` in vier Vorlagen
(falsch — C-Formatierung kennt weder Dezimalkomma noch Tausenderpunkt). Der
Bildschirm zeigte deshalb `2501.38 €`, während im erzeugten Beleg `2.501,38 €`
stand. Zwei Kopien einer Regel driften; hier war die zweite von Anfang an
daneben. Wer eine dritte Stelle braucht, importiert von hier — und schreibt die
Umwandlung nicht noch einmal auf.

Die Beleg-PDF-Darstellung (auch Englisch) liegt in `services/belegsprache/`.
Hier bleibt die deutsche UI-Darstellung; Betrag und Menge nutzen dieselbe
zustandsfreie Rechenregel wie `Belegdarstellung` für `de` (kein locale.setlocale).

Warum kein `locale.setlocale`: Das ist ein prozessweiter, nicht
thread-sicherer Zustand und setzt voraus, dass die passende Locale im Image
erzeugt wurde (im schlanken Debian-Basisimage ist sie es nicht). Die Regel für
deutsche Zahlen ist zu einfach, um dafür eine Umgebungsabhängigkeit einzugehen.
"""
import re
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape

from app.zeit import ZEITZONE, kalendertag
from app.services.beleg_status import badge_klasse, etikett
from app.services.belegsprache import darstellung as beleg_darstellung

_DE = beleg_darstellung("de")
_PLATZHALTER = "\x00"
_SETUP_PFAD = "/setup"
_SETUP_LINK = f'<a href="{_SETUP_PFAD}">{_SETUP_PFAD}</a>'


def betrag(wert, nachkommastellen: int = 2) -> str:
    """`Decimal("2501.38")` → `"2.501,38"` — Zahl ohne Währungszeichen.

    Gibt es getrennt von `euro`, weil die Kennzahl-Kacheln der Übersicht die
    Zahl groß und das € klein daneben setzen; dort würde ein mitgeliefertes €
    doppelt stehen. `nachkommastellen=0` ist für ebendiese Kacheln gedacht:
    Cent sind dort Lärm.

    Dieselbe kaufmännische Rundung und Trennzeichenregel wie Belegdarstellung.de,
    zusaetzlich mit waehlbaren Nachkommastellen fuer die UI-Kacheln.
    """
    zahl = wert if isinstance(wert, Decimal) else Decimal(str(wert))
    stufe = Decimal(1).scaleb(-nachkommastellen)
    zahl = zahl.quantize(stufe, rounding=ROUND_HALF_UP)
    return (
        f"{zahl:,.{nachkommastellen}f}"
        .replace(",", _PLATZHALTER)
        .replace(".", ",")
        .replace(_PLATZHALTER, ".")
    )


def euro(wert) -> str:
    """`Decimal("2501.38")` → `"2.501,38 €"`."""
    return _DE.format_betrag(wert)


def menge(wert) -> str:
    """`Decimal("14.0000")` → `"14"`, `Decimal("2.5000")` → `"2,5"`."""
    return _DE.format_menge(wert)


def _als_utc(wert: datetime) -> datetime:
    """Naive Zeitstempel gelten als UTC. Alle Zeitspalten der Anwendung sind
    timestamptz (aware); ein naiver Wert kaeme nur von einer Uhr ohne Zone, und
    astimezone() wuerde ihn sonst still als Systemzeit des Containers lesen."""
    return wert.replace(tzinfo=timezone.utc) if wert.tzinfo is None else wert


def datum_de(wert, kurz: bool = False) -> str:
    """Kalendertag als TT.MM.JJJJ (kurz: TT.MM.JJ); ein Zeitstempel zaehlt in
    Europe/Berlin, ein naiver gilt als UTC."""
    if wert is None:
        return "-"
    if isinstance(wert, datetime):
        wert = kalendertag(_als_utc(wert))
    return wert.strftime("%d.%m.%y" if kurz else "%d.%m.%Y")


def monat_de(wert) -> str:
    """Kalendermonat als MM/JJJJ (Leistungsmonat in UI, PDF und Rechnungstext)."""
    if wert is None:
        return ""
    return f"{wert.month:02d}/{wert.year:04d}"


def zeitpunkt_de(wert) -> str:
    """Zeitstempel als TT.MM.JJJJ HH:MM in Europe/Berlin, ohne Sekunden."""
    if wert is None:
        return "-"
    return _als_utc(wert).astimezone(ZEITZONE).strftime("%d.%m.%Y %H:%M")


def uhrzeit_de(wert) -> str:
    """Uhrzeit HH:MM in Europe/Berlin (Zeitstempel, naiv = UTC)."""
    if wert is None:
        return "-"
    return _als_utc(wert).astimezone(ZEITZONE).strftime("%H:%M")


_NAMENSRAUM = re.compile(r"\[namespace-uri\(\)='[^']*'\]")


def pruefort(ort: str | None) -> str:
    """Ort einer Mustang-Meldung (XPath) lesbar und gekürzt: ohne `*:`, Namensraum und
    `[1]`, höchstens die letzten drei Schritte, davor „…/“."""
    schritte = [s for s in _NAMENSRAUM.sub("", ort or "").replace("*:", "").split("/") if s]
    schritte = [s[:-3] if s.endswith("[1]") else s for s in schritte]
    return ("…/" if len(schritte) > 3 else "") + "/".join(schritte[-3:])


def mit_setup_link(text: str) -> Markup:
    """Fehlertext escaped; nur der Pfad /setup wird zum Anker (#205).

    Bewusst kein `|safe` auf dem Rohtext: fremde Zeichen in der Query bleiben
    maskiert, der eine bekannte Pfad wird nach dem Escapen ersetzt.
    """
    escaped = str(escape(text or ""))
    return Markup(escaped.replace(_SETUP_PFAD, _SETUP_LINK))


def registriere_darstellungsfilter(templates: Jinja2Templates) -> None:
    """Macht `|euro` und `|menge` in einem Jinja-Environment verfügbar.

    Muss JEDE Instanz einzeln bekommen: In diesem Projekt hält jeder Router
    sein eigenes Environment (dieselbe Lage wie bei
    `branding.register_branding_globals`). Ein hier vergessener Router fällt
    nicht beim Start auf, sondern erst beim Aufruf seiner Seite. Dagegen steht
    die Drift-Wache in `tests/test_geldformat.py`.
    """
    templates.env.filters["beleg_bezeichnung"] = _DE.bezeichnung
    templates.env.filters["euro"] = euro
    templates.env.filters["betrag"] = betrag
    templates.env.filters["menge"] = menge
    templates.env.filters["beleg_etikett"] = etikett
    templates.env.filters["beleg_badge"] = badge_klasse
    templates.env.filters["mit_setup_link"] = mit_setup_link
    templates.env.filters["datum_de"] = datum_de
    templates.env.filters["monat_de"] = monat_de
    templates.env.filters["zeitpunkt_de"] = zeitpunkt_de
    templates.env.filters["uhrzeit_de"] = uhrzeit_de
    templates.env.filters["pruefort"] = pruefort
