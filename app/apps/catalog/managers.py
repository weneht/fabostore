from django.contrib.postgres.lookups import Unaccent
from django.contrib.postgres.search import TrigramWordSimilarity
from django.db import models
from django.db.models import Exists, OuterRef, Q
from django.db.models.functions import Greatest, Lower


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

    def search(self, text: str):
        """Wyszukiwanie po marce, modelu i nazwie pokładu (bez polskich znaków, z literówkami)."""
        text = (text or "").strip()
        if not text:
            return self.none()
        words = text.split()
        condition = Q()
        for word in words:
            condition &= (
                Q(name__unaccent__icontains=word)
                | Q(brand__name__unaccent__icontains=word)
                | Q(decks__name_pl__unaccent__icontains=word, decks__is_published=True)
                | Q(decks__name_en__unaccent__icontains=word, decks__is_published=True)
            )
        exact = self.filter(condition).values("pk")
        haystack_model = Lower(Unaccent("name"))
        haystack_brand = Lower(Unaccent("brand__name"))
        similarity = Greatest(
            TrigramWordSimilarity(text.lower(), haystack_model),
            TrigramWordSimilarity(text.lower(), haystack_brand),
        )
        return (
            self.annotate(similarity=similarity)
            .filter(Q(pk__in=exact) | Q(similarity__gte=0.45))
            .order_by("-similarity", "brand__name", "name")
        )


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
