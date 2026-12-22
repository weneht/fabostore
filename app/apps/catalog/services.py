"""Zasilanie katalogu z fabo: idempotentne upserty i ukrywanie (bez kasowania)."""

from __future__ import annotations

import logging
from datetime import datetime

from django.db import transaction
from django.utils.text import slugify

from .exceptions import CatalogSyncError
from .models import BoatBrand, BoatModel, Deck, DeckImage, DeckVariant

logger = logging.getLogger("apps.catalog")


def _unique_slug(*, base: str, queryset, instance_pk=None, max_length: int = 140) -> str:
    """Slug unikalny w ramach podanego querysetu (dopisuje -2, -3…)."""
    root = (slugify(base) or "item")[: max_length - 6]
    candidate = root
    counter = 2
    while queryset.exclude(pk=instance_pk).filter(slug=candidate).exists():
        candidate = f"{root}-{counter}"
        counter += 1
    return candidate


@transaction.atomic
def upsert_boat_brand(*, external_id: str, name: str, is_published: bool = True) -> tuple[BoatBrand, bool]:
    """Tworzy lub aktualizuje markę łodzi. Zwraca (marka, czy_utworzona)."""
    brand = BoatBrand.objects.select_for_update().filter(external_id=external_id).first()
    created = brand is None
    if created:
        brand = BoatBrand(external_id=external_id)
    if created or brand.name != name:
        brand.slug = _unique_slug(base=name, queryset=BoatBrand.objects.all(), instance_pk=brand.pk)
    brand.name = name
    brand.is_published = is_published
    brand.save()
    return brand, created


@transaction.atomic
def upsert_boat_model(
    *,
    external_id: str,
    brand_external_id: str,
    name: str,
    year_from: int | None = None,
    year_to: int | None = None,
    description_pl: str = "",
    description_en: str = "",
    is_published: bool = True,
) -> tuple[BoatModel, bool]:
    """Tworzy lub aktualizuje model łodzi. Marka musi już istnieć."""
    brand = BoatBrand.objects.filter(external_id=brand_external_id).first()
    if brand is None:
        raise CatalogSyncError(f"Nieznana marka łodzi: {brand_external_id}")

    boat_model = BoatModel.objects.select_for_update().filter(external_id=external_id).first()
    created = boat_model is None
    if created:
        boat_model = BoatModel(external_id=external_id)
    if created or boat_model.name != name or boat_model.brand_id != brand.pk:
        boat_model.slug = _unique_slug(
            base=name, queryset=BoatModel.objects.filter(brand=brand), instance_pk=boat_model.pk, max_length=180
        )
    boat_model.brand = brand
    boat_model.name = name
    boat_model.year_from = year_from
    boat_model.year_to = year_to
    boat_model.description_pl = description_pl or ""
    boat_model.description_en = description_en or ""
    boat_model.is_published = is_published
    boat_model.save()
    return boat_model, created


VARIANT_FIELDS = (
    "deck_brand",
    "top_color_code",
    "top_color_name",
    "top_color_hex",
    "bottom_color_code",
    "bottom_color_name",
    "bottom_color_hex",
    "pattern",
    "style",
    "position",
    "is_published",
)


def _sync_variants(*, deck: Deck, variants: list[dict]) -> None:
    """Ustawia warianty pokładu na pełny stan z fabo; brakujące usuwa (razem z ich grafikami)."""
    existing = {variant.external_id: variant for variant in deck.variants.all()}
    sent_ids = set()
    for payload in variants:
        external_id = payload["external_id"]
        sent_ids.add(external_id)
        variant = existing.get(external_id) or DeckVariant(deck=deck, external_id=external_id)
        for field in VARIANT_FIELDS:
            default = DeckVariant._meta.get_field(field).get_default()
            value = payload.get(field, default)
            setattr(variant, field, default if value is None else value)
        variant.save()
    # Pojedyncze delete(), żeby django-cleanup usunął pliki grafik wariantów
    for external_id, variant in existing.items():
        if external_id not in sent_ids:
            variant.delete()


@transaction.atomic
def upsert_deck(
    *,
    external_id: str,
    boat_model_external_id: str,
    name_pl: str,
    name_en: str = "",
    description_pl: str = "",
    description_en: str = "",
    position: int = 0,
    is_published: bool = True,
    updated_at: datetime | None = None,
    variants: list[dict] | None = None,
) -> tuple[Deck, bool, bool]:
    """Tworzy lub aktualizuje pokład razem z wariantami (pełny stan).

    Zwraca (pokład, czy_utworzony, czy_pominięty). Zmiana starsza niż zapisana
    (``updated_at`` < ``fabo_updated_at``) jest pomijana — chroni przed ponowieniami
    tasków fabo w złej kolejności. Pokład bez opublikowanego wariantu nie jest widoczny.
    """
    boat_model = BoatModel.objects.filter(external_id=boat_model_external_id).first()
    if boat_model is None:
        raise CatalogSyncError(f"Nieznany model łodzi: {boat_model_external_id}")

    deck = Deck.objects.select_for_update().filter(external_id=external_id).first()
    created = deck is None
    if created:
        deck = Deck(external_id=external_id)
    elif updated_at and deck.fabo_updated_at and updated_at < deck.fabo_updated_at:
        logger.info("Pominięto starszą wersję pokładu external_id=%s", external_id)
        return deck, False, True

    deck.boat_model = boat_model
    deck.name_pl = name_pl
    deck.name_en = name_en or ""
    deck.description_pl = description_pl or ""
    deck.description_en = description_en or ""
    deck.position = position or 0
    deck.is_published = is_published
    deck.fabo_updated_at = updated_at or deck.fabo_updated_at
    deck.save()
    _sync_variants(deck=deck, variants=variants or [])
    return deck, created, False


def hide_boat_brand(*, external_id: str) -> bool:
    """Ukrywa markę (DELETE z fabo). Zwraca False, gdy nie istnieje."""
    return BoatBrand.objects.filter(external_id=external_id).update(is_published=False) > 0


def hide_boat_model(*, external_id: str) -> bool:
    return BoatModel.objects.filter(external_id=external_id).update(is_published=False) > 0


def hide_deck(*, external_id: str) -> bool:
    return Deck.objects.filter(external_id=external_id).update(is_published=False) > 0


@transaction.atomic
def upsert_deck_image(
    *,
    deck_external_id: str,
    external_id: str,
    file,
    kind: str = DeckImage.Kind.PATTERN_RENDER,
    position: int = 0,
    variant_external_id: str = "",
    pattern: str = "",
) -> tuple[DeckImage, bool]:
    """Zapisuje grafikę pokładu (nadpisuje plik przy ponownym wysłaniu).

    Grafika wzoru należy do wariantu (``variant_external_id``), zdjęcie realizacji — do całego pokładu.
    Mapa kolorów należy do pokładu i wzoru (``pattern``); nowa zastępuje poprzednią mapę tego wzoru.
    """
    deck = Deck.objects.filter(external_id=deck_external_id).first()
    if deck is None:
        raise CatalogSyncError(f"Nieznany pokład: {deck_external_id}")
    variant = None
    if variant_external_id:
        variant = deck.variants.filter(external_id=variant_external_id).first()
        if variant is None:
            raise CatalogSyncError(f"Nieznany wariant pokładu: {variant_external_id}")
    image = DeckImage.objects.select_for_update().filter(deck=deck, external_id=external_id).first()
    created = image is None
    if created:
        image = DeckImage(deck=deck, external_id=external_id)
    if kind == DeckImage.Kind.COLOR_MAP:
        # Pojedyncze delete(), żeby django-cleanup usunął pliki
        for old in DeckImage.objects.filter(deck=deck, kind=kind, pattern=pattern).exclude(external_id=external_id):
            old.delete()
    # Przy aktualizacji stary plik usuwa django-cleanup po zapisie nowego
    image.kind = kind
    image.variant = variant
    image.pattern = pattern
    image.position = position or 0
    image.image.save(file.name, file, save=False)
    image.save()
    return image, created


def delete_deck_image(*, deck_external_id: str, external_id: str) -> bool:
    """Usuwa grafikę pokładu wraz z plikiem."""
    image = DeckImage.objects.filter(deck__external_id=deck_external_id, external_id=external_id).first()
    if image is None:
        return False
    image.delete()
    return True


@transaction.atomic
def bulk_sync_catalog(*, brands: list[dict], models: list[dict], decks: list[dict]) -> dict:
    """Pełna synchronizacja (pierwsze zasilenie): marki → modele → pokłady w jednej transakcji."""
    summary = {
        "brands": {"created": 0, "updated": 0},
        "models": {"created": 0, "updated": 0},
        "decks": {"created": 0, "updated": 0, "skipped": 0},
    }
    for payload in brands:
        _, created = upsert_boat_brand(**payload)
        summary["brands"]["created" if created else "updated"] += 1
    for payload in models:
        _, created = upsert_boat_model(**payload)
        summary["models"]["created" if created else "updated"] += 1
    for payload in decks:
        _, created, skipped = upsert_deck(**payload)
        key = "skipped" if skipped else ("created" if created else "updated")
        summary["decks"][key] += 1
    return summary
