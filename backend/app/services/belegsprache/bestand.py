from app.services.belegsprache.grundlagen import Belegsprache, resolve_belegsprache
from app.services.belegsprache.modell import Belegdarstellung
from app.services.belegsprache.texte_de import DARSTELLUNG_DE
from app.services.belegsprache.texte_en import DARSTELLUNG_EN

_DE = Belegdarstellung(**DARSTELLUNG_DE)
_EN = Belegdarstellung(**DARSTELLUNG_EN)

_DARSTELLUNGEN: dict[Belegsprache, Belegdarstellung] = {"de": _DE, "en": _EN}


def darstellung(sprache: Belegsprache) -> Belegdarstellung:
    """Liefert die unveraenderliche Darstellung zur Sprache (zustandslos)."""
    return _DARSTELLUNGEN[sprache]


def belegdarstellung(beleg) -> Belegdarstellung:
    """Sprache des Belegs -> Darstellung. Unbekannt = harter Fehler vor Ausgabe.

    Nur ein fehlendes Feld (None) gilt als Deutsch; ein leerer oder fremder
    Code wirft, statt den Beleg still deutsch zu beschriften. Eine Stelle fuer
    PDF und ZUGFeRD-XML (337-1).
    """
    roh = getattr(beleg, "document_language", None)
    if roh is None:
        roh = "de"
    return darstellung(resolve_belegsprache(roh))
