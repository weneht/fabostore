"""Publiczne API dla vendeck.com (``/api/public/v1/``): po zmianie zostały tylko leady (tu: dostęp, CORS, limity)."""

import pytest
from django.urls import reverse
from rest_framework.throttling import ScopedRateThrottle

pytestmark = pytest.mark.django_db

ORIGIN = "https://vendeck.com"


def _get(client, lang=None):
    return client.get(reverse("public_api:lead-config"), {"lang": lang} if lang else {}, HTTP_ORIGIN=ORIGIN)


def test_public_without_api_key_and_login(client):
    assert _get(client).status_code == 200


def test_cors_header_for_vendeck_only(client):
    response = _get(client)
    assert response["Access-Control-Allow-Origin"] == ORIGIN
    other = client.get(reverse("public_api:lead-config"), HTTP_ORIGIN="https://evil.example")
    assert "Access-Control-Allow-Origin" not in other


def test_cors_not_on_fabo_api(api_client):
    response = api_client.get(reverse("api:leads"), HTTP_ORIGIN=ORIGIN)
    assert "Access-Control-Allow-Origin" not in response


def test_cors_preflight_for_post(client):
    response = client.options(
        reverse("public_api:leads"),
        HTTP_ORIGIN=ORIGIN,
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
    )
    assert response.status_code == 200
    assert "POST" in response["Access-Control-Allow-Methods"]


def test_config_not_cached(client):
    assert "no-store" in _get(client)["Cache-Control"]


def test_throttle(client, monkeypatch):
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"public": "2/min"})
    assert _get(client).status_code == 200
    assert _get(client).status_code == 200
    response = _get(client)
    assert response.status_code == 429
    assert "Retry-After" in response


def test_unknown_language(client):
    response = _get(client, lang="fr")
    assert response.status_code == 400
    assert "lang" in response.json()


def test_config_read_only(client):
    assert client.put(reverse("public_api:lead-config"), {}, HTTP_ORIGIN=ORIGIN).status_code == 405


def test_config_lists_products_in_language(client):
    config = _get(client, "en").json()
    products = {p["slug"]: p for p in config["products"]}
    assert list(products) == ["template-foil", "primer-3m", "solve", "flat-fenders"]
    assert products["template-foil"] == {"slug": "template-foil", "name": "Template foil", "asks_boat": True}
    assert products["solve"]["asks_boat"] is False
