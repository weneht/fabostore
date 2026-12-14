"""Odczyt katalogu: zapytania dla API buildu vendeck.com (tylko obiekty widoczne wg reguł z API_FABO.md §2.3)."""

from __future__ import annotations

from django.db.models import Prefetch

from .models import BoatBrand, BoatModel, Deck, DeckImage, DeckVariant


def published_decks_prefetch() -> Prefetch:
    """Widoczne pokłady modelu (``published_decks``) z grafikami i opublikowanymi wariantami."""
    images = Prefetch(
        "images", queryset=DeckImage.objects.order_by("kind", "position", "pk"), to_attr="prefetched_images"
    )
    variants = Prefetch(
        "variants", queryset=DeckVariant.objects.filter(is_published=True), to_attr="published_variants"
    )
    return Prefetch(
        "decks",
        queryset=Deck.objects.published().prefetch_related(images, variants),
        to_attr="published_decks",
    )


def published_models_prefetch() -> Prefetch:
    """Widoczne modele marki (``published_models``) z pokładami."""
    return Prefetch(
        "boat_models",
        queryset=BoatModel.objects.published()
        .select_related("brand")
        .prefetch_related(published_decks_prefetch())
        .order_by("name"),
        to_attr="published_models",
    )


def published_catalog():
    """Cały widoczny katalog: marki → modele (``published_models``) → pokłady (``published_decks``)."""
    return BoatBrand.objects.with_published_models().prefetch_related(published_models_prefetch()).order_by("name")
