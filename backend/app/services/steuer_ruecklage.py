"""Pauschale GmbH-Steuer-Ruecklage fuer die Uebersicht.

Die Kennzahl „Geschaetzte Steuerabgaben“ nutzt diese Saetze auf den Nettoumsatz
(ohne Ausgaben im System = Gewinn-Schaetzung). Konfigurierbar in den Einstellungen.
"""
from decimal import Decimal, ROUND_HALF_UP

from app.models.company import (
    DEFAULT_GEWERBE_HEBESATZ,
    DEFAULT_KST_PERCENT,
    DEFAULT_SOLI_AUF_KST_PERCENT,
    Company,
)

# DEFAULT_* kommen aus models.company (server_default der Spalten);
# hier re-exportiert, damit Maske und Kennzahl dieselbe Konstante nutzen.
GEWERBESTEUER_MESSZAHL = Decimal("0.035")

KST_PERCENT_MIN = Decimal("0")
KST_PERCENT_MAX = Decimal("50")
SOLI_PERCENT_MIN = Decimal("0")
SOLI_PERCENT_MAX = Decimal("20")
HEBESATZ_MIN = 200
HEBESATZ_MAX = 900


def steuerruecklage_anteil(company: Company | None) -> Decimal:
    """Anteil auf Nettoumsatz: KSt inkl. Soli plus Gewerbesteuer."""
    kst = _kst_satz(company)
    soli = _soli_auf_kst(company)
    hebesatz = Decimal(_gewerbe_hebesatz(company))
    return (
        kst * (Decimal("1") + soli)
        + GEWERBESTEUER_MESSZAHL * hebesatz / Decimal("100")
    )


def steuerruecklage_anteil_prozent(company: Company | None) -> Decimal:
    """Anteil als Prozentzahl fuer die Anzeige (z. B. 29,83)."""
    return (steuerruecklage_anteil(company) * Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP,
    )


def kst_satz_percent(company: Company | None) -> Decimal:
    """Geltender KSt-Satz als Prozentzahl, auch wenn die Firma keinen hat.

    Die drei Spalten kamen erst mit Migration 010; eine Firmenzeile im
    Arbeitsspeicher (noch nicht eingefuegt) traegt sie als None. Wer die Werte
    ungeprueft in eine Anzeige gibt, bekommt dort `None` zu sehen oder, beim
    Betragsfilter, eine `InvalidOperation`. Deshalb liegt der Rueckfall hier
    und nicht in jeder Vorlage einzeln.
    """
    if company is None or company.kst_satz_percent is None:
        return DEFAULT_KST_PERCENT
    return Decimal(company.kst_satz_percent)


def soli_auf_kst_percent(company: Company | None) -> Decimal:
    """Geltender Soli-Satz auf die Koerperschaftsteuer als Prozentzahl."""
    if company is None or company.soli_auf_kst_percent is None:
        return DEFAULT_SOLI_AUF_KST_PERCENT
    return Decimal(company.soli_auf_kst_percent)


def gewerbe_hebesatz(company: Company | None) -> int:
    """Geltender Gewerbehebesatz der Gemeinde."""
    if company is None or company.gewerbe_hebesatz is None:
        return DEFAULT_GEWERBE_HEBESATZ
    return company.gewerbe_hebesatz


def _kst_satz(company: Company | None) -> Decimal:
    return kst_satz_percent(company) / Decimal("100")


def _soli_auf_kst(company: Company | None) -> Decimal:
    return soli_auf_kst_percent(company) / Decimal("100")


def _gewerbe_hebesatz(company: Company | None) -> int:
    return gewerbe_hebesatz(company)


def _prozent_feld(
    roh: str, *, begriff: str, mini: Decimal, maxi: Decimal,
) -> tuple[Decimal | None, str | None]:
    """Ein Prozentfeld: Zahl inkl. NaN/Infinity ablehnen, dann Bereich."""
    try:
        wert = Decimal(roh.replace(",", ".").strip())
    except (ArithmeticError, ValueError):
        return None, f"{begriff} muss eine Zahl sein."
    # NaN/sNaN/Infinity: Decimal nimmt sie an; Vergleich wuerde InvalidOperation.
    if not wert.is_finite():
        return None, f"{begriff} muss eine Zahl sein."
    if not (mini <= wert <= maxi):
        return None, f"{begriff} muss zwischen {mini} und {maxi} % liegen."
    return wert, None


def _hebesatz_feld(roh: str) -> tuple[int | None, str | None]:
    begriff = "Gewerbehebesatz"
    try:
        wert = int(roh.strip())
    except (ArithmeticError, ValueError):
        return None, f"{begriff} muss eine Zahl sein."
    if not (HEBESATZ_MIN <= wert <= HEBESATZ_MAX):
        return None, (
            f"{begriff} muss zwischen {HEBESATZ_MIN} und {HEBESATZ_MAX} liegen."
        )
    return wert, None


def eingaben_lesen(
    kst_percent: str,
    soli_percent: str,
    hebesatz: str,
) -> tuple[dict, dict[str, str]]:
    """Liest die drei Steuerfelder; liefert (werte, fehler_je_feld).

    werte hat kst_satz_percent/soli_auf_kst_percent/gewerbe_hebesatz nur
    sinnvoll, wenn fehler leer ist. Jedes Feld wird einzeln geprueft.
    """
    fehler: dict[str, str] = {}
    kst, meldung = _prozent_feld(
        kst_percent, begriff="Körperschaftsteuer",
        mini=KST_PERCENT_MIN, maxi=KST_PERCENT_MAX,
    )
    if meldung:
        fehler["kst_satz_percent"] = meldung
    soli, meldung = _prozent_feld(
        soli_percent, begriff="Solidaritätszuschlag",
        mini=SOLI_PERCENT_MIN, maxi=SOLI_PERCENT_MAX,
    )
    if meldung:
        fehler["soli_auf_kst_percent"] = meldung
    hebe, meldung = _hebesatz_feld(hebesatz)
    if meldung:
        fehler["gewerbe_hebesatz"] = meldung
    if fehler:
        return {}, fehler
    return {
        "kst_satz_percent": kst,
        "soli_auf_kst_percent": soli,
        "gewerbe_hebesatz": hebe,
    }, {}
