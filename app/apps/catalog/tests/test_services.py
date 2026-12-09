from datetime import timedelta

import pytest
from django.utils import timezone, translation

from apps.catalog.exceptions import CatalogSyncError
from apps.catalog.models import BoatModel, Deck, DeckVariant
from apps.catalog.services import (
    bulk_sync_catalog,
    hide_deck,
    upsert_boat_brand,
    upsert_boat_model,
    upsert_deck,
)

pytestmark = pytest.mark.django_db


def test_upsert_brand_is_idempotent_and_updates_slug():
    brand, created = upsert_boat_brand(external_id="b1", name="Quicksilver")
    assert created and brand.slug == "quicksilver"
    brand, created = upsert_boat_brand(external_id="b1", name="Quicksilver Activ")
    assert not created and brand.slug == "quicksilver-activ"


def test_brand_slug_unique():
    upsert_boat_brand(external_id="b1", name="Jeanneau")
    brand, _ = upsert_boat_brand(external_id="b2", name="Jeanneau")
    assert brand.slug == "jeanneau-2"


def test_model_requires_existing_brand():
    with pytest.raises(CatalogSyncError):
        upsert_boat_model(external_id="m1", brand_external_id="missing", name="X")


def test_deck_stale_update_is_skipped(catalog):
    now = timezone.now()
    upsert_deck(external_id="d1", boat_model_external_id="m1", name_pl="Nowa", updated_at=now)
    deck, created, skipped = upsert_deck(
        external_id="d1", boat_model_external_id="m1", name_pl="Stara", updated_at=now - timedelta(minutes=5)
    )
    assert skipped and not created
    assert Deck.objects.get(external_id="d1").name_pl == "Nowa"


def test_english_falls_back_to_polish(catalog):
    deck, _, _ = upsert_deck(external_id="d2", boat_model_external_id="m1", name_pl="Tylko PL")
    with translation.override("en"):
        assert Deck.objects.get(pk=deck.pk).name == "Tylko PL"
        assert Deck.objects.get(external_id="d1").name == "Grey teak deck"
        assert BoatModel.objects.get(external_id="m1").description == "Opis PL"


def test_hide_deck_removes_model_from_published(catalog):
    assert BoatModel.objects.published().filter(pk=catalog["model"].pk).exists()
    assert hide_deck(external_id="d1")
    assert not BoatModel.objects.published().filter(pk=catalog["model"].pk).exists()


def test_bulk_sync_counts():
    summary = bulk_sync_catalog(
        brands=[{"external_id": "b1", "name": "Sea Ray"}],
        models=[{"external_id": "m1", "brand_external_id": "b1", "name": "SPX 190"}],
        decks=[{"external_id": "d1", "boat_model_external_id": "m1", "name_pl": "Pokład"}],
    )
    assert summary["brands"]["created"] == 1
    assert summary["models"]["created"] == 1
    assert summary["decks"]["created"] == 1


@pytest.mark.parametrize("query", ["bayliner", "BAYLINER 742", "742", "baylinr", "teak"])
def test_search_finds_model(catalog, query):
    results = BoatModel.objects.published().search(query)
    assert catalog["model"].pk in {m.pk for m in results}


def test_search_ignores_polish_characters():
    upsert_boat_brand(external_id="b9", name="Łódź Polska")
    upsert_boat_model(external_id="m9", brand_external_id="b9", name="Żaglówka 5")
    upsert_deck(
        external_id="d9",
        boat_model_external_id="m9",
        name_pl="P",
        variants=[{"external_id": "v9", "deck_brand": "vendeck"}],
    )
    assert BoatModel.objects.published().search("zaglowka").exists()


def test_stale_update_keeps_variants(catalog):
    now = timezone.now()
    upsert_deck(
        external_id="d1",
        boat_model_external_id="m1",
        name_pl="Nowa",
        updated_at=now,
        variants=[
            {"external_id": "v1", "deck_brand": "vendeck"},
        ],
    )
    upsert_deck(external_id="d1", boat_model_external_id="m1", name_pl="Stara", updated_at=now - timedelta(minutes=1))
    assert DeckVariant.objects.filter(deck__external_id="d1").count() == 1


def test_variant_label(catalog):
    variant = DeckVariant.objects.get(external_id="v1")
    assert variant.label == "VENDECK · Teak (03) / Black (01) · P3 · S2"
    assert variant.colors_label == "Teak (03) / Black (01)"
