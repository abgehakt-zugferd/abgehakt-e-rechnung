"""Amtliche Nummernmuster der USt-IdNr. je EU-Mitgliedstaat (#314).

Nur der Teil hinter dem Laenderpraefix. EU-27 plus XI (Nordirland);
andere Praefixe (CH, GB, NO …) werden nicht geprueft. GR wird wie EL
behandelt (siehe aufteilen_ust_id in ust_id_pruefung).
"""
from __future__ import annotations

import re

from app.services.ust_id_pruefung import aufteilen_ust_id, pruefe_ust_id_format

# Praefix -> (Muster fuer den Teil hinter dem Praefix, kurze Beschreibung).
# Muster vollstaendig verankert (re.fullmatch). Eine Tabelle, eine Stelle.
UST_ID_MUSTER: dict[str, tuple[str, str]] = {
    "AT": (r"U\d{8}", "U und 8 Ziffern"),
    "BE": (r"[01]\d{9}", "0 oder 1 und 9 Ziffern"),
    "BG": (r"\d{9,10}", "9 oder 10 Ziffern"),
    "CY": (r"\d{8}[A-Z]", "8 Ziffern und 1 Buchstabe"),
    "CZ": (r"\d{8,10}", "8 bis 10 Ziffern"),
    "DE": (r"\d{9}", "9 Ziffern"),
    "DK": (r"\d{8}", "8 Ziffern"),
    "EE": (r"\d{9}", "9 Ziffern"),
    "EL": (r"\d{9}", "9 Ziffern"),
    "ES": (r"[A-Z0-9]\d{7}[A-Z0-9]", "Zeichen, 7 Ziffern, Zeichen"),
    "FI": (r"\d{8}", "8 Ziffern"),
    "FR": (r"[A-HJ-NP-Z0-9]{2}\d{9}", "2 Zeichen und 9 Ziffern"),
    "HR": (r"\d{11}", "11 Ziffern"),
    "HU": (r"\d{8}", "8 Ziffern"),
    "IE": (r"\d{7}[A-W][A-I]?|\d[A-Z]\d{5}[A-W]", "irisches Nummernmuster"),
    "IT": (r"\d{11}", "11 Ziffern"),
    "LT": (r"\d{9}|\d{12}", "9 oder 12 Ziffern"),
    "LU": (r"\d{8}", "8 Ziffern"),
    "LV": (r"\d{11}", "11 Ziffern"),
    "MT": (r"\d{8}", "8 Ziffern"),
    "NL": (r"\d{9}B\d{2}", "9 Ziffern, B, 2 Ziffern"),
    "PL": (r"\d{10}", "10 Ziffern"),
    "PT": (r"\d{9}", "9 Ziffern"),
    "RO": (r"\d{2,10}", "2 bis 10 Ziffern"),
    "SE": (r"\d{12}", "12 Ziffern"),
    "SI": (r"\d{8}", "8 Ziffern"),
    "SK": (r"\d{10}", "10 Ziffern"),
    "XI": (r"\d{9}|\d{12}|GD\d{3}|HA\d{3}", "9/12 Ziffern oder GD/HA+3"),
}


def pruefe_ust_id_landesformat(roh: str | None) -> str | None:
    """Fehlermeldung bei Musterverstoss, sonst None.

    Unlesbare Nummern (Zeichen ausser A-Z/0-9) melden die Grobpruefung, auch
    bei Nicht-EU-Praefixen. Lesbare Nicht-EU-Nummern werden nicht geprueft.
    """
    teile = aufteilen_ust_id(roh) if roh is not None else None
    if teile is None:
        # Der Pruefweg ruft pruefe_ust_id_format sonst nirgends auf; Altbestand
        # aus der Zeit vor der Grobpruefung beim Speichern faellt nur hier auf.
        return pruefe_ust_id_format(roh)
    land, nummer = teile
    eintrag = UST_ID_MUSTER.get(land)
    if eintrag is None:
        return None
    muster, beschreibung = eintrag
    if re.fullmatch(muster, nummer):
        return None
    # land ist der VIES-Code (GR→EL); die Meldung zeigt bewusst denselben Code.
    kanonisch = f"{land}{nummer}"
    return (
        f"USt-IdNr. {kanonisch} entspricht nicht dem Format für {land} "
        f"(erwartet: {beschreibung})."
    )
