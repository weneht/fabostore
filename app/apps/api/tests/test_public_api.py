"""Publiczne API dla vendeck.com: katalog i wyszukiwarka."""

import json

import pytest
from django.urls import reverse
from rest_framework.throttling import ScopedRateThrottle

from apps.catalog.services import upsert_boat_brand, upsert_boat_model, upsert_deck, upsert_deck_image

pytestmark = pytest.mark.django_db

ORIGIN = "https://vendeck.com"


def _get(client, name, lang=None, **kwargs):
    params = {"lang": lang} if lang else {}
    params.update(kwargs.pop("params", {}))
    return client.get(reverse(f"public_api:{name}", kwargs=kwargs or None), params, HTTP_ORIGIN=ORIGIN)


def _model_kwargs(catalog):
    return {"brand_slug": catalog["brand"].slug, "model_slug": catalog["model"].slug}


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


# --- dostęp, CORS, cache ------------------------------------------------------


def test_public_without_api_key_and_login(client, catalog):
    response = _get(client, "brands")
    assert response.status_code == 200
    assert response.json()["brands"][0] == {"name": "Bayliner", "slug": "bayliner", "logo": None, "models_count": 1}


def test_cors_header_for_vendeck_only(client, catalog):
    response = _get(client, "brands")
    assert response["Access-Control-Allow-Origin"] == ORIGIN
    other = client.get(reverse("public_api:brands"), HTTP_ORIGIN="https://evil.example")
    assert "Access-Control-Allow-Origin" not in other


def test_cors_not_on_fabo_api(api_client):
    response = api_client.get(reverse("api:leads"), HTTP_ORIGIN=ORIGIN)
    assert "Access-Control-Allow-Origin" not in response


def test_cors_preflight_for_post(client):
    response = client.options(
        reverse("public_api:search"),
        HTTP_ORIGIN=ORIGIN,
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
    )
    assert response.status_code == 200
    assert "POST" in response["Access-Control-Allow-Methods"]


def test_cache_headers_and_etag(client, catalog):
    response = _get(client, "catalog")
    assert "public" in response["Cache-Control"] and "max-age=300" in response["Cache-Control"]
    etag = response["ETag"]
    again = client.get(reverse("public_api:catalog"), HTTP_IF_NONE_MATCH=etag)
    assert again.status_code == 304


def test_etag_changes_with_language(client, catalog):
    pl = _get(client, "catalog", lang="pl")
    en = _get(client, "catalog", lang="en")
    assert pl["ETag"] != en["ETag"]
    assert en["Content-Language"] == "en"


def test_throttle(client, catalog, monkeypatch):
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"public": "2/min"})
    assert _get(client, "brands").status_code == 200
    assert _get(client, "brands").status_code == 200
    response = _get(client, "brands")
    assert response.status_code == 429
    assert "Retry-After" in response


def test_unknown_language(client, catalog):
    response = _get(client, "brands", lang="fr")
    assert response.status_code == 400
    assert "lang" in response.json()


def test_read_only(client, catalog):
    response = client.post(reverse("public_api:brands"), {}, HTTP_ORIGIN=ORIGIN)
    assert response.status_code == 405


# --- wyszukiwarka -------------------------------------------------------------


def test_search(client, catalog_with_render):
    response = _get(client, "search", params={"q": "baylin"})
    data = response.json()
    assert response.status_code == 200
    assert "max-age=60" in response["Cache-Control"]
    assert data["query"] == "baylin" and data["too_short"] is False
    result = data["results"][0]
    assert result["brand"] == {"name": "Bayliner", "slug": "bayliner"}
    assert result["name"] == "742 Cuddy" and result["slug"] == "742-cuddy"
    assert result["decks_count"] == 1
    assert result["deck_brands"] == ["VENDECK"]
    assert result["thumbnail"].startswith("http://testserver/media/catalog/decks/d1/img1")


def test_search_many_words_and_typo(client, catalog):
    assert _get(client, "search", params={"q": "Bayliner 742"}).json()["results"]
    assert _get(client, "search", params={"q": "baylinr"}).json()["results"]


def test_search_too_short(client, catalog):
    data = _get(client, "search", params={"q": "b"}).json()
    assert data == {"query": "b", "min_length": 2, "too_short": True, "results": []}


def test_search_empty(client, catalog):
    data = _get(client, "search").json()
    assert data["results"] == [] and data["too_short"] is False


def test_search_hides_unpublished(client, catalog):
    upsert_boat_brand(external_id="b1", name="Bayliner", is_published=False)
    assert _get(client, "search", params={"q": "bayliner"}).json()["results"] == []


# --- marki i modele -----------------------------------------------------------


def test_brand_detail(client, catalog):
    data = _get(client, "brand", brand_slug="bayliner").json()
    assert data["name"] == "Bayliner"
    assert [m["slug"] for m in data["models"]] == ["742-cuddy"]


def test_brand_without_visible_models_404(client, catalog):
    upsert_boat_brand(external_id="b2", name="Pusta")
    upsert_boat_model(external_id="m2", brand_external_id="b2", name="Bez pokładów")
    assert _get(client, "brand", brand_slug="pusta").status_code == 404
    assert [b["slug"] for b in _get(client, "brands").json()["brands"]] == ["bayliner"]


def test_model_detail(client, catalog_with_render):
    response = _get(client, "model", **_model_kwargs(catalog_with_render))
    data = response.json()
    assert response.status_code == 200
    assert data["description"] == "Opis PL"
    deck = data["decks"][0]
    assert deck["name"] == "Pokład teak szary"
    variant = deck["variants"][0]
    assert variant["label"] == "VENDECK · Teak (03) / Black (01) · P3 · S2"
    assert variant["colors_label"] == "Teak (03) / Black (01)"
    assert variant["top_color"] == {"code": "03", "name": "Teak", "hex": "#876345"}
    assert variant["pattern"] == "P3" and variant["style"] == "S2"
    assert variant["image"].startswith("http://testserver/media/")
    assert deck["realization_images"] == []
    assert {m["slug"] for m in data["materials"]} == {"esthec", "sikafloor", "teak", "evadek"}


def test_model_detail_variant_without_render(client, catalog):
    data = _get(client, "model", **_model_kwargs(catalog)).json()
    assert data["decks"][0]["variants"][0]["image"] is None
    assert data["thumbnail"] is None


def test_model_detail_english_with_fallback(client, catalog):
    data = _get(client, "model", lang="en", **_model_kwargs(catalog)).json()
    assert data["decks"][0]["name"] == "Grey teak deck"
    assert data["description"] == "Opis PL"  # brak EN → PL
    teak = next(m for m in data["materials"] if m["slug"] == "teak")
    assert teak["name"] != "Teak naturalny"  # tekst UI po angielsku


def test_model_detail_german_falls_back_to_english(client, catalog):
    response = _get(client, "model", lang="de", **_model_kwargs(catalog))
    assert response["Content-Language"] == "de"
    data = response.json()
    assert data["decks"][0]["name"] == "Grey teak deck"  # brak DE → EN
    assert data["description"] == "Opis PL"  # brak DE i EN → PL


def test_model_detail_404(client, catalog):
    response = _get(client, "model", brand_slug="bayliner", model_slug="nie-ma")
    assert response.status_code == 404
    assert "detail" in response.json()


def test_unpublished_deck_hides_model(client, catalog):
    upsert_deck(external_id="d1", boat_model_external_id="m1", name_pl="Pokład", is_published=False)
    assert _get(client, "model", **_model_kwargs(catalog)).status_code == 404


def test_no_internal_fields(client, catalog_with_render):
    body = json.dumps(_get(client, "catalog").json())
    for internal in ("external_id", "is_published", "fabo_updated_at", '"b1"', '"m1"', '"d1"', '"v1"'):
        assert internal not in body


# --- cały katalog -------------------------------------------------------------


def test_catalog(client, catalog_with_render, django_assert_max_num_queries):
    upsert_boat_model(external_id="m2", brand_external_id="b1", name="642 Cuddy")
    upsert_deck(
        external_id="d2",
        boat_model_external_id="m2",
        name_pl="Pokład 2",
        variants=[{"external_id": "v2", "deck_brand": "evadek"}],
    )
    with django_assert_max_num_queries(8):
        response = _get(client, "catalog")
    data = response.json()
    brand = data["brands"][0]
    assert brand["slug"] == "bayliner"
    assert [m["name"] for m in brand["models"]] == ["642 Cuddy", "742 Cuddy"]
    assert brand["models"][0]["decks"][0]["deck_brands"] == ["EVADEK"]
    assert len(data["materials"]) == 4
