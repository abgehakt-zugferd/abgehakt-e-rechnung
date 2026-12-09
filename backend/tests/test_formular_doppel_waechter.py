"""Waechter gegen Doppel in Kunden- und Firmenmaske (329-4, 329-5).

Architektur-Lint: Der Text ist hier die Regel selbst (eine Anforderung, eine
Stelle). Kommentare zaehlen nicht mit.
"""
from __future__ import annotations

import re
from pathlib import Path

_APP = Path(__file__).resolve().parents[1] / "app"
_VORLAGEN = _APP / "templates"
_JINJA_KOMMENTAR = re.compile(r"\{#.*?#\}", re.S)


def _py_zeilen_ohne_kommentar(pfad: Path) -> list[str]:
    return [
        z for z in pfad.read_text(encoding="utf-8").splitlines()
        if not z.lstrip().startswith("#")
    ]


_ANSCHRIFT = (
    "name", "address_line1", "address_line2", "zip_code", "city", "country",
    "email", "phone",
)


def test_anschrift_setzen_nicht_in_den_formularmodulen():
    """329-4: Kunden- und Firmenmaske setzen die Anschrift nicht selbst, sondern
    ueber einen gemeinsamen Baustein in services/adresse.py."""
    muster = re.compile(rf"\.({'|'.join(_ANSCHRIFT)})\s*=[^=]")
    treffer = []
    for name in ("kundenformular.py", "firmenformular.py"):
        for z in _py_zeilen_ohne_kommentar(_APP / "services" / name):
            if muster.search(z):
                treffer.append(f"{name}: {z.strip()}")
    assert treffer == [], treffer
    adresse = "\n".join(_py_zeilen_ohne_kommentar(_APP / "services" / "adresse.py"))
    assert "def anschrift_uebernehmen(" in adresse


def test_fehlerbox_ohne_feldfehler_nur_im_partial():
    """329-5: Die allgemeine Fehlerbox steht nur in der Zusammenfassungs-Partial."""
    treffer = []
    for pfad in sorted(_VORLAGEN.rglob("*.html")):
        ohne = _JINJA_KOMMENTAR.sub("", pfad.read_text(encoding="utf-8"))
        if re.search(r"\{%\s*if\s+not\s+fehler\s+and\s+error\s*%\}", ohne):
            treffer.append(pfad.relative_to(_VORLAGEN).as_posix())
    assert treffer == ["partials/formular_fehler_zusammenfassung.html"], treffer


def test_anschrift_pflichtfelder_nur_in_adresse():
    """329-7: Welche Anschriftfelder Pflicht sind, steht einmal in
    services/adresse.py; Masken und Ersteinrichtung importieren es."""
    muster = re.compile(
        r"""\(\s*["']name["']\s*,\s*["']address_line1["']\s*,"""
        r"""\s*["']zip_code["']\s*,\s*["']city["']\s*,?\s*\)""",
    )
    treffer = []
    for pfad in sorted(_APP.rglob("*.py")):
        text = "\n".join(_py_zeilen_ohne_kommentar(pfad))
        if muster.search(text):
            treffer.append(pfad.relative_to(_APP).as_posix())
    assert treffer == ["services/adresse.py"], treffer


def test_anschrift_pflicht_nur_von_anschrift_pruefen_geurteilt():
    """332-1: Ob die Anschrift vollstaendig ist, urteilt nur
    adresse.anschrift_pruefen; niemand sonst prueft die Pflichtfelder per strip()."""
    treffer = []
    for pfad in sorted(_APP.rglob("*.py")):
        if pfad.relative_to(_APP).as_posix() == "services/adresse.py":
            continue
        for z in _py_zeilen_ohne_kommentar(pfad):
            if "ANSCHRIFT_PFLICHTFELDER" in z and ".strip()" in z:
                treffer.append(f"{pfad.relative_to(_APP).as_posix()}: {z.strip()}")
    assert treffer == [], treffer


# Nur die vier Anschrift-Pflichtfelder, nicht bank_name/contact_name/vat_id_vies_name.
_ANSCHRIFT_NOT = re.compile(
    r"\bnot\s+\w+\.(?:address_line1|zip_code|city|name)\b",
)


def test_anschrift_not_pruefung_nur_ueber_adresse():
    """332-2: Pruefregeln und Ersteinrichtung pruefen Anschrift nicht per
    `not obj.feld`, sondern ueber die eine Stelle in services/adresse.py."""
    bereiche = [
        _APP / "services" / "pruefregeln",
        _APP / "services" / "ersteinrichtung.py",
    ]
    treffer = []
    for bereich in bereiche:
        pfade = (
            sorted(bereich.rglob("*.py"))
            if bereich.is_dir()
            else [bereich]
        )
        for pfad in pfade:
            for z in _py_zeilen_ohne_kommentar(pfad):
                if _ANSCHRIFT_NOT.search(z):
                    treffer.append(
                        f"{pfad.relative_to(_APP).as_posix()}: {z.strip()}"
                    )
    assert treffer == [], treffer


_STEUER_DEFAULT_ZUWEISUNG = (
    "DEFAULT_KST_PERCENT =",
    "DEFAULT_SOLI_AUF_KST_PERCENT =",
    "DEFAULT_GEWERBE_HEBESATZ =",
)
_STEUER_DECIMAL = re.compile(r'Decimal\(\s*["\'](?:15\.00|5\.50)["\']\s*\)')


def test_steuer_vorgaben_nur_im_modell():
    """332-3: KSt/Soli/Hebesatz-Vorgaben stehen einmal in models/company.py;
    Services importieren sie, setzen sie nicht erneut und schreiben die
    Decimal-Literale nicht ein zweites Mal."""
    zuweisungen: dict[str, list[str]] = {m: [] for m in _STEUER_DEFAULT_ZUWEISUNG}
    decimals = []
    for pfad in sorted(_APP.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        for z in _py_zeilen_ohne_kommentar(pfad):
            for muster in _STEUER_DEFAULT_ZUWEISUNG:
                if muster in z:
                    zuweisungen[muster].append(rel)
            if _STEUER_DECIMAL.search(z) and rel != "models/company.py":
                decimals.append(f"{rel}: {z.strip()}")
    for muster, orte in zuweisungen.items():
        assert orte == ["models/company.py"], f"{muster}: {orte}"
    assert decimals == [], decimals


# Nur Name-/Adress-Befunde der Anschrift, nicht TAX_ID / BUYER_MISSING / VAT_ID.
_ANSCHRIFT_BEFUND = re.compile(
    r'["\'](?:SELF_BILLING_)?(?:SELLER|BUYER)_(?:NAME|ADDRESS)_MISSING["\']',
)


def test_anschrift_befunde_nur_in_anschrift_modul():
    """335: Codes *_NAME_MISSING / *_ADDRESS_MISSING entstehen nur in
    pruefregeln/anschrift.py; Aussteller und Empfaenger rufen den Baustein."""
    treffer = []
    bereich = _APP / "services" / "pruefregeln"
    for pfad in sorted(bereich.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        for z in _py_zeilen_ohne_kommentar(pfad):
            if _ANSCHRIFT_BEFUND.search(z):
                treffer.append(rel)
    assert set(treffer) == {"services/pruefregeln/anschrift.py"}, treffer
    text = "\n".join(
        _py_zeilen_ohne_kommentar(bereich / "anschrift.py")
    )
    assert "def anschrift_befunde(" in text


def test_belegrollen_nur_einmal_im_pruefkontext():
    """336-1: Die Rollen eines Belegs entstehen einmal (validator._pruefkontext,
    Feld Pruefkontext.rollen); keine Pruefregel ruft besetzung( selbst."""
    treffer = []
    for pfad in sorted((_APP / "services" / "pruefregeln").rglob("*.py")):
        for z in _py_zeilen_ohne_kommentar(pfad):
            if "besetzung(" in z:
                treffer.append(f"{pfad.relative_to(_APP).as_posix()}: {z.strip()}")
    assert treffer == [], treffer


def _app_treffer_literal(fragment: str) -> list[str]:
    treffer = []
    for pfad in sorted(_APP.rglob("*.py")):
        for z in _py_zeilen_ohne_kommentar(pfad):
            if fragment in z:
                treffer.append(pfad.relative_to(_APP).as_posix())
    return treffer


def test_zahlbar_ohne_abzug_nur_in_belegsprache_de():
    """D-6: Fallback „Zahlbar ohne Abzug.“ steht nur in texte_de.py."""
    assert _app_treffer_literal("Zahlbar ohne Abzug.") == [
        "services/belegsprache/texte_de.py",
    ]


def test_storno_zahlungstext_nur_in_belegsprache_de():
    """D-6: Storno-Zahlungstext steht nur in texte_de.py (PDF und XML)."""
    assert _app_treffer_literal(
        "Stornorechnung zur ursprünglichen Rechnung."
    ) == [
        "services/belegsprache/texte_de.py",
    ]


def test_zahlungsempfaenger_und_zahlungstext_je_einmal():
    """D-6: Wer das Geld bekommt, bestimmt nur services/zahlungsempfaenger.py;
    die Zahlungstext-Fallbacks liest nur belegsprache/zahlungstext_ausgabe.py."""
    defs, leser = [], []
    for pfad in sorted(_APP.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        for z in _py_zeilen_ohne_kommentar(pfad):
            if re.search(r"def\s+(_hat_)?zahlungs_?empfaenger\b", z):
                defs.append(rel)
            if re.search(r"\.fallback_(zahlbar|gutschrift_\w+|storno)\b", z):
                leser.append(rel)
    assert defs == ["services/zahlungsempfaenger.py"], defs
    assert set(leser) == {"services/belegsprache/zahlungstext_ausgabe.py"}, leser


def test_belegdarstellung_nur_in_belegsprache():
    """337-1: Beleg -> Darstellung loest nur belegsprache.belegdarstellung auf;
    pdf_generator und der Zahlungstext rufen sie, statt die Sprache selbst zu lesen."""
    defs, selbst = [], []
    for pfad in sorted(_APP.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        for z in _py_zeilen_ohne_kommentar(pfad):
            if re.search(r"def\s+belegdarstellung\b", z):
                defs.append(rel)
        if rel.startswith("services/pdf_generator/") or rel.endswith("zahlungstext_ausgabe.py"):
            text = "\n".join(_py_zeilen_ohne_kommentar(pfad))
            if "resolve_belegsprache(" in text:
                selbst.append(rel)
    assert defs == ["services/belegsprache/bestand.py"], defs
    assert selbst == [], selbst


# D-5: Ersteinrichtung speichert und prueft Stammdaten nicht selbst.
_SETUP_VERBOTEN = (
    "setattr(",
    "pruefe_iban(",
    "pruefe_bic(",
    "land_pruefen(",
    "normalisiere_iban(",
    "normalisiere_bic(",
)


def test_setup_prueft_und_setzt_stammdaten_nicht_selbst():
    """D-5: setup.py ruft weder setattr noch Bank-/Land-Pruefung selbst;
    Stammdaten laufen ueber firmenformular.stammdaten_*."""
    treffer = []
    for z in _py_zeilen_ohne_kommentar(_APP / "routers" / "setup.py"):
        for fragment in _SETUP_VERBOTEN:
            if fragment in z:
                treffer.append(f"{fragment}: {z.strip()}")
    assert treffer == [], treffer
    text = "\n".join(_py_zeilen_ohne_kommentar(_APP / "services" / "firmenformular.py"))
    assert "def stammdaten_pruefen(" in text
    assert "def stammdaten_uebernehmen(" in text


def test_rechtsform_auswahl_nur_als_makro():
    """338-1: Die Rechtsform-Auswahl steht einmal (feld.auswahl in
    partials/formular_feld.html); Einrichtung und Firmenmaske rufen das Makro."""
    treffer = []
    for pfad in sorted(_VORLAGEN.rglob("*.html")):
        ohne = _JINJA_KOMMENTAR.sub("", pfad.read_text(encoding="utf-8"))
        if 'name="rechtsform"' in ohne:
            treffer.append(pfad.relative_to(_VORLAGEN).as_posix())
    assert treffer == [], treffer
    for rel in ("setup/index.html", "settings/firma_formular.html"):
        text = _JINJA_KOMMENTAR.sub("", (_VORLAGEN / rel).read_text(encoding="utf-8"))
        assert "feld.auswahl('rechtsform'" in text, rel


# D-7..D-9: Anzeige (Geld, Monat, Datum) nur ueber darstellung.py.
# Muster bewusst eng: strftime("%Y%m") / "%Y%m%d" (Kundennummer, ZUGFeRD 102)
# und TT.MM.JJJJ in belegsprache/Services bleiben erlaubt; verboten ist nur
# Monatsanzeige "%m... und Geld-replace ausserhalb darstellung/belegsprache.
_ERLAUBT_GELD_MONAT = ("darstellung.py",)
_ERLAUBT_GELD_PREFIX = "services/belegsprache/"
# 339-3: auch die f-String-Formen (.month:02d, :%m/%Y, :%m.%Y) zaehlen als Monat.
_STRFTIME_MONAT = re.compile(
    r"""strftime\(\s*['"]%m|\.month:02d|:%m[/.]%Y"""
)
_GELD_REPLACE = re.compile(r"""\.replace\(\s*["']\.["']\s*,\s*["'],["']\s*\)""")


def test_vorlagen_ohne_strftime():
    """D-7..D-9: Vorlagen formatieren Datum/Zeit nur ueber Darstellungsfilter."""
    treffer = []
    for pfad in sorted(_VORLAGEN.rglob("*.html")):
        ohne = _JINJA_KOMMENTAR.sub("", pfad.read_text(encoding="utf-8"))
        for z in ohne.splitlines():
            if "strftime(" in z:
                treffer.append(
                    f"{pfad.relative_to(_VORLAGEN).as_posix()}: {z.strip()}"
                )
    assert treffer == [], treffer


def test_monat_und_geld_nur_in_darstellung():
    """D-7/D-9: kein Monats-strftime und kein Geld-replace ausser darstellung
    und belegsprache (dort Betrag/Menge der Beleg-PDF-Sprache)."""
    monat, geld = [], []
    for pfad in sorted(_APP.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        if rel in _ERLAUBT_GELD_MONAT or rel.startswith(_ERLAUBT_GELD_PREFIX):
            continue
        for z in _py_zeilen_ohne_kommentar(pfad):
            if _STRFTIME_MONAT.search(z):
                monat.append(f"{rel}: {z.strip()}")
            if _GELD_REPLACE.search(z):
                geld.append(f"{rel}: {z.strip()}")
    assert (monat, geld) == ([], []), {"monat": monat, "geld": geld}


def test_geld_nur_in_belegsprache():
    """339-1: Das deutsche Geldformat (replace-Kette) steht nur in
    belegsprache/grundlagen; darstellung.betrag gibt an betrag_de weiter."""
    geld = []
    for pfad in sorted(_APP.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        if rel.startswith(_ERLAUBT_GELD_PREFIX):
            continue
        for z in _py_zeilen_ohne_kommentar(pfad):
            if _GELD_REPLACE.search(z) or re.search(r"""\{\w+:\.2f\}""", z):
                geld.append(f"{rel}: {z.strip()}")
    assert geld == [], geld


def test_tagesdatum_nur_in_darstellung():
    """D-9 (Nachzug): TT.MM.JJJJ formatiert nur darstellung.datum_de.
    belegsprache/ bleibt ausgenommen: dort formatiert Belegdarstellung das Datum
    je Belegsprache, und darstellung importiert belegsprache (Zyklus)."""
    treffer = []
    for pfad in sorted(_APP.rglob("*.py")):
        rel = pfad.relative_to(_APP).as_posix()
        if rel == "darstellung.py" or rel.startswith("services/belegsprache/"):
            continue
        for z in _py_zeilen_ohne_kommentar(pfad):
            # 339-3: auch %d.%m.%y und die f-String-Form {d:%d.%m.%Y}.
            if re.search(r"""strftime\(\s*["']%d\.%m\.|:%d\.%m\.""", z):
                treffer.append(f"{rel}: {z.strip()}")
    assert treffer == [], treffer
