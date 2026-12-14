"""API buildu vendeck.com (``/api/build/v1/``): cały katalog, tylko z kluczem ``BuildAPIKey``."""

import json

import pytest
from django.urls import reverse
from rest_framework.throttling import ScopedRateThrottle

from apps.catalog.services import upsert_boat_model, upsert_deck, upsert_deck_image

pytestmark = pytest.mark.django_db

ORIGIN = "https://vendeck.com"


def _get(client, name, lang=None, **extra):
    params = {"lang": lang} if lang else {}
    return client.get(reverse(f"build_api:{name}"), params, **extra)


@pytest.fixture
def catalog_with_render(catalog, image_file):
    upsert_deck_image(
        deck_external_id="d1",
        external_id="img1",
        file=image_file("render.png"),
        kind="pattern_render",
        variant_external_id="v1",
    )
    return catalog


# --- dostęp: tylko klucz buildu -----------------------------------------------


def test_requires_key(client, catalog):
    assert _get(client, "catalog").status_code == 403


def test_wrong_key(client, catalog):
    assert _get(client, "catalog", HTTP_AUTHORIZATION="Api-Key zly.klucz").status_code == 403


def test_fabo_key_does_not_open_build_api(api_client, catalog):
    """Klucz fabo (APIKey) nie działa w API buildu."""
    assert _get(api_client, "catalog").status_code == 403


def test_build_key_does_not_open_fabo_api(build_client):
    assert build_client.get(reverse("api:leads")).status_code == 403


def test_revoked_key(build_client, build_key):
    build_key.revoked = True
    build_key.save()
    assert _get(build_client, "catalog").status_code == 403


def test_no_cors(build_client, catalog):
    response = _get(build_client, "catalog", HTTP_ORIGIN=ORIGIN)
    assert response.status_code == 200
    assert "Access-Control-Allow-Origin" not in response


def test_read_only(build_client, catalog):
    assert build_client.post(reverse("build_api:catalog"), {}).status_code == 405


def test_removed_public_catalog_endpoints(client, catalog):
    """Dawne publiczne endpointy katalogu nie istnieją."""
    for path in ("search/?q=bay", "catalog/", "brands/", "brands/bayliner/", "brands/bayliner/models/742-cuddy/"):
        assert client.get(f"/api/public/v1/{path}", HTTP_ORIGIN=ORIGIN).status_code == 404


# --- cache, język, limit ------------------------------------------------------


def test_cache_headers_and_etag(build_client, catalog):
    response = _get(build_client, "catalog")
    assert "private" in response["Cache-Control"] and "max-age=300" in response["Cache-Control"]
    assert "public" not in response["Cache-Control"]
    again = _get(build_client, "catalog", HTTP_IF_NONE_MATCH=response["ETag"])
    assert again.status_code == 304


def test_etag_changes_with_language(build_client, catalog):
    pl = _get(build_client, "catalog", lang="pl")
    en = _get(build_client, "catalog", lang="en")
    assert pl["ETag"] != en["ETag"]
    assert en["Content-Language"] == "en"


def test_unknown_language(build_client, catalog):
    response = _get(build_client, "catalog", lang="fr")
    assert response.status_code == 400
    assert "lang" in response.json()


def test_throttle(build_client, catalog, monkeypatch):
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"build": "2/min"})
    assert _get(build_client, "catalog").status_code == 200
    assert _get(build_client, "catalog").status_code == 200
    response = _get(build_client, "catalog")
    assert response.status_code == 429
    assert "Retry-After" in response


# --- cały katalog -------------------------------------------------------------


def test_no_internal_fields(build_client, catalog_with_render):
    body = json.dumps(_get(build_client, "catalog").json())
    for internal in ("external_id", "is_published", "fabo_updated_at", '"b1"', '"m1"', '"d1"', '"v1"'):
        assert internal not in body


# --- cały katalog -------------------------------------------------------------


def test_catalog(build_client, catalog_with_render, django_assert_max_num_queries):
    upsert_boat_model(external_id="m2", brand_external_id="b1", name="642 Cuddy")
    upsert_deck(
        external_id="d2",
        boat_model_external_id="m2",
        name_pl="Pokład 2",
        variants=[{"external_id": "v2", "deck_brand": "evadek"}],
    )
    with django_assert_max_num_queries(8):
        response = _get(build_client, "catalog")
    data = response.json()
    brand = data["brands"][0]
    assert brand["slug"] == "bayliner"
    assert [m["name"] for m in brand["models"]] == ["642 Cuddy", "742 Cuddy"]
    assert brand["models"][0]["decks"][0]["deck_brands"] == ["EVADEK"]
    assert len(data["materials"]) == 4
