"""Mapy kolorów pokładu: przyjęcie z fabo i odczyt w API buildu."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.catalog.models import DeckImage
from apps.catalog.services import upsert_deck


def _map_file(name="mapa.webp", fmt="WEBP", mode="RGBA", **options):
    buffer = io.BytesIO()
    Image.new(mode, (40, 30), (255, 0, 0, 128)[: len(mode)]).save(buffer, format=fmt, **options)
    return SimpleUploadedFile(name, buffer.getvalue())


def _put(client, image_id="map1", file=None, **fields):
    data = {"file": file or _map_file(lossless=True), "kind": "color_map", "pattern": "P3", **fields}
    return client.put(reverse("api:deck-image", args=["d1", image_id]), data, format="multipart")


def _deck(build_client):
    response = build_client.get(reverse("build_api:catalog"))
    assert response.status_code == 200
    return response.json()["brands"][0]["models"][0]["decks"][0]


def test_color_map_in_build_api(api_client, build_client, catalog):
    assert _deck(build_client)["color_maps"] == []
    file = _map_file(lossless=True)
    content = file.read()
    file.seek(0)
    response = _put(api_client, file=file)
    assert response.status_code == 201, response.content
    image = DeckImage.objects.get()
    assert image.variant is None and image.pattern == "P3"
    with image.image.open("rb") as saved:
        assert saved.read() == content

    deck = _deck(build_client)
    assert [item["pattern"] for item in deck["color_maps"]] == ["P3"]
    assert deck["color_maps"][0]["image"].startswith("http") and deck["color_maps"][0]["image"].endswith(".webp")


def test_color_map_is_never_cover_or_render(api_client, build_client, catalog):
    _put(api_client)
    model = build_client.get(reverse("build_api:catalog")).json()["brands"][0]["models"][0]
    assert model["thumbnail"] is None
    assert model["decks"][0]["variants"][0]["image"] is None
    assert model["decks"][0]["realization_images"] == []


@pytest.mark.parametrize(
    "file_kwargs",
    [{"quality": 90}, {"name": "mapa.jpg", "fmt": "JPEG", "mode": "RGB"}],
    ids=["webp-stratny", "jpeg"],
)
def test_lossy_color_map_rejected(api_client, catalog, file_kwargs):
    response = _put(api_client, file=_map_file(**file_kwargs))
    assert response.status_code == 400 and "file" in response.json()
    assert not DeckImage.objects.exists()


@pytest.mark.parametrize(
    "file_kwargs",
    [{"name": "mapa.png", "fmt": "PNG"}, {"lossless": True, "icc_profile": b"x" * 11}],
    ids=["png", "webp-z-metadanymi"],
)
def test_lossless_color_map_accepted(api_client, catalog, file_kwargs):
    assert _put(api_client, file=_map_file(**file_kwargs)).status_code == 201


def test_color_map_field_rules(api_client, catalog):
    assert "pattern" in _put(api_client, pattern="").json()
    assert "variant_external_id" in _put(api_client, variant_external_id="v1").json()
    assert "pattern" in _put(api_client, kind="realization").json()


def test_new_color_map_replaces_previous_of_same_pattern(api_client, catalog):
    _put(api_client, image_id="map1")
    storage, old_name = DeckImage.objects.get().image.storage, DeckImage.objects.get().image.name
    assert _put(api_client, image_id="map2").status_code == 201
    assert _put(api_client, image_id="map2").status_code == 200
    assert _put(api_client, image_id="map3", pattern="P4").status_code == 201
    assert set(DeckImage.objects.values_list("external_id", "pattern")) == {("map2", "P3"), ("map3", "P4")}
    assert storage.exists(old_name)  # plik znika dopiero po commicie transakcji


def test_color_map_hidden_without_published_variant_of_pattern(api_client, build_client, catalog):
    _put(api_client)
    variants = [
        {"external_id": "v1", "deck_brand": "vendeck", "pattern": "P3", "is_published": False},
        {"external_id": "v2", "deck_brand": "vendeck", "pattern": "P4"},
    ]
    upsert_deck(external_id="d1", boat_model_external_id="m1", name_pl="Pokład", variants=variants)
    assert _deck(build_client)["color_maps"] == []
    assert DeckImage.objects.filter(kind="color_map").exists()
