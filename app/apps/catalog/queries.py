"""Odczyt katalogu: zapytania dla publicznego API i stron (tylko obiekty widoczne wg reguł z API_FABO.md §2.3)."""

from __future__ import annotations

from django.db.models import Count, Prefetch, Q

from .models import BoatBrand, BoatModel, Deck, DeckImage, DeckVariant

SEARCH_MIN_LENGTH = 2
SEARCH_MAX_LENGTH = 100
SEARCH_LIMIT = 30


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


def normalize_search_query(query: str | None) -> str:
    return (query or "").strip()[:SEARCH_MAX_LENGTH]


def search_boat_models(*, query: str, limit: int = SEARCH_LIMIT) -> list[BoatModel]:
    """Modele łodzi pasujące do frazy (marka, model, nazwa pokładu), w kolejności trafności.

    Fraza krótsza niż ``SEARCH_MIN_LENGTH`` → pusta lista.
    """
    query = normalize_search_query(query)
    if len(query) < SEARCH_MIN_LENGTH:
        return []
    ids = list(BoatModel.objects.published().search(query).values_list("pk", flat=True).distinct()[: limit * 3])
    # Zachowaj kolejność trafności, usuń duplikaty z joinów
    ordered_ids = list(dict.fromkeys(ids))[:limit]
    by_id = BoatModel.objects.select_related("brand").prefetch_related(published_decks_prefetch()).in_bulk(ordered_ids)
    return [by_id[pk] for pk in ordered_ids if pk in by_id]


def published_brands():
    """Widoczne marki z liczbą widocznych modeli (``models_count``)."""
    return BoatBrand.objects.with_published_models().annotate(
        models_count=Count(
            "boat_models",
            filter=Q(boat_models__in=BoatModel.objects.published()),
            distinct=True,
        )
    )


def get_published_brand(*, slug: str) -> BoatBrand | None:
    """Widoczna marka z modelami (``published_models``) albo None."""
    return (
        BoatBrand.objects.with_published_models()
        .prefetch_related(published_models_prefetch())
        .filter(slug=slug)
        .first()
    )


def get_published_boat_model(*, brand_slug: str, model_slug: str) -> BoatModel | None:
    """Widoczny model łodzi z pokładami (``published_decks``) albo None."""
    return (
        BoatModel.objects.published()
        .select_related("brand")
        .prefetch_related(published_decks_prefetch())
        .filter(brand__slug=brand_slug, slug=model_slug)
        .first()
    )


def published_catalog():
    """Cały widoczny katalog: marki → modele (``published_models``) → pokłady (``published_decks``)."""
    return BoatBrand.objects.with_published_models().prefetch_related(published_models_prefetch()).order_by("name")
