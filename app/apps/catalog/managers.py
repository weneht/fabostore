from django.db import models
from django.db.models import Exists, OuterRef


class BoatBrandQuerySet(models.QuerySet):
    def published(self):
        return self.filter(is_published=True)

    def with_published_models(self):
        """Marki, które mają co najmniej jeden opublikowany model z opublikowanym pokładem."""
        from .models import BoatModel

        model_ids = BoatModel.objects.published().values("brand_id")
        return self.published().filter(pk__in=model_ids)


class BoatModelQuerySet(models.QuerySet):
    def published(self):
        """Opublikowane modele opublikowanych marek, mające min. jeden widoczny pokład."""
        from .models import Deck

        visible_decks = Deck.objects.published().filter(boat_model=OuterRef("pk"))
        return self.filter(Exists(visible_decks), is_published=True, brand__is_published=True)


class DeckQuerySet(models.QuerySet):
    def published(self):
        """Widoczne pokłady: opublikowane, w widocznej gałęzi i z min. jednym opublikowanym wariantem."""
        from .models import DeckVariant

        variants = DeckVariant.objects.filter(deck=OuterRef("pk"), is_published=True)
        return self.filter(
            Exists(variants),
            is_published=True,
            boat_model__is_published=True,
            boat_model__brand__is_published=True,
        )
