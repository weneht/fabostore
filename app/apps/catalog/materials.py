"""Alternatywne materiały pokładowe — prezentowane subtelnie obok katalogu VENDECK.

Lista statyczna: to nie jest katalog z fabo, tylko informacja o usłudze (pokład na wymiar, wycena).
Źródło: repozytorium marki (03_produkty/linie-produktowe, architektura oferty) i aquavendo.com.
Esthec, Sikafloor, teak — materiał do wyboru w usłudze VENDECK; EVADEK — osobna marka (bez „by VENDECK”).
"""

from dataclasses import dataclass

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class DeckMaterial:
    slug: str
    name: str | Promise
    maker: str
    description: Promise
    url: str = ""


ALTERNATIVE_MATERIALS: tuple[DeckMaterial, ...] = (
    DeckMaterial(
        slug="esthec",
        name="Esthec",
        maker="",
        description=_("Sztywny pokład kompozytowy z wyglądem klasycznego drewna — bez wycinki drzew."),
    ),
    DeckMaterial(
        slug="sikafloor",
        name="Sikafloor",
        maker="Sika",
        description=_("Syntetyczne pokrycie pokładu od Sika, przygotowane na wymiar Twojej łodzi."),
    ),
    DeckMaterial(
        slug="teak",
        name=_("Teak naturalny"),
        maker="",
        description=_("Prawdziwe drewno — klasyka jachtingu. Wymaga regularnego mycia i olejowania."),
    ),
    DeckMaterial(
        slug="evadek",
        name="EVADEK",
        maker="",
        description=_("Pianka EVA frezowana na wymiar. Osobna marka — alternatywa dla VENDECK."),
        url="https://evadek.pl/",
    ),
)

# Wybór materiału w leadzie: VENDECK (rdzeń oferty) na początku, potem alternatywy
LEAD_MATERIALS: tuple[DeckMaterial, ...] = (
    DeckMaterial(
        slug="vendeck",
        name="VENDECK",
        maker="",
        description=_("Pianka PE frezowana na wymiar — nasz główny pokład."),
    ),
    *ALTERNATIVE_MATERIALS,
)

MATERIAL_CHOICES: list[tuple[str, str | Promise]] = [(material.slug, material.name) for material in LEAD_MATERIALS]
