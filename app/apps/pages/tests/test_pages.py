import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_home_pl_and_en(client):
    assert client.get("/").status_code == 200
    response = client.get("/en/")
    assert response.status_code == 200
    assert 'lang="en"' in response.content.decode()


def test_privacy_pl_placeholders(client):
    response = client.get(reverse("pages:privacy"))
    html = response.content.decode()
    assert response.status_code == 200
    assert "Lokalizacja łodzi" in html and 'id="location"' in html
    assert "[uzupełnij: nazwa firmy]" in html


def test_privacy_en_with_controller(client, settings):
    settings.PRIVACY_CONTROLLER_NAME = "Firma Test sp. z o.o."
    settings.PRIVACY_CONTACT_EMAIL = "rodo@example.com"
    settings.PRIVACY_LEAD_RETENTION_YEARS = 3
    html = client.get("/en/privacy-policy/").content.decode()
    assert "Boat location" in html and "Firma Test sp. z o.o." in html
    assert 'href="mailto:rodo@example.com"' in html and "3 years" in html
    assert "uzupełnij" not in html


def test_lead_form_links_to_location_policy(client):
    html = client.get(reverse("leads:create")).content.decode()
    assert reverse("pages:privacy") + "#location" in html


def test_sw_static_cache_only_in_prod(client, settings):
    settings.DEBUG = True
    assert "const CACHE_STATIC = false;" in client.get("/sw.js").content.decode()
    settings.DEBUG = False
    assert "const CACHE_STATIC = true;" in client.get("/sw.js").content.decode()


def test_pwa_files(client):
    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200 and manifest.json()["display"] == "standalone"
    sw = client.get("/sw.js")
    assert sw.status_code == 200 and sw["Service-Worker-Allowed"] == "/"
    assert "/offline/" in sw.content.decode()
    assert client.get("/offline/").status_code == 200
    assert client.get("/robots.txt").status_code == 200


def test_healthz(client):
    response = client.get("/healthz/")
    assert response.status_code == 200 and response.json()["status"] == "ok"


def test_language_switch(client):
    response = client.post("/i18n/setlang/", {"language": "en", "next": "/skanowanie/"})
    assert response.status_code == 302
    assert response.url == "/en/scan/"


@pytest.mark.parametrize(
    ("language", "next_url", "expected"),
    [
        ("pl", "/en/scan/", "/skanowanie/"),
        ("pl", "/en/", "/"),
        ("pl", "/en/catalog/", "/katalog/"),
        ("en", "/katalog/", "/en/catalog/"),
    ],
)
def test_language_switch_both_ways(client, language, next_url, expected):
    client.cookies["django_language"] = "en" if language == "pl" else "pl"
    response = client.post("/i18n/setlang/", {"language": language, "next": next_url})
    assert response.status_code == 302
    assert response.url == expected


def test_referrer_policy_allows_map_tiles(client):
    # OSM blokuje kafelki bez Referer — polityka nie może być „same-origin”
    response = client.get("/")
    assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"
