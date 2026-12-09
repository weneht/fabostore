import pytest
from django.urls import reverse
from django.utils import translation

pytestmark = pytest.mark.django_db


def test_public_pages_without_login(client, catalog):
    model = catalog["model"]
    for url in [
        reverse("pages:home"),
        reverse("catalog:brands"),
        reverse("catalog:brand", kwargs={"brand_slug": catalog["brand"].slug}),
        model.get_absolute_url(),
    ]:
        response = client.get(url)
        assert response.status_code == 200, url
    response = client.get(model.get_absolute_url())
    assert "Pokład teak szary" in response.content.decode()


def test_english_version(client, catalog):
    with translation.override("en"):
        url = catalog["model"].get_absolute_url()
    assert url.startswith("/en/")
    response = client.get(url)
    assert response.status_code == 200
    assert "Grey teak deck" in response.content.decode()


def test_search_htmx_returns_partial(client, catalog):
    response = client.get(reverse("catalog:search"), {"q": "bayliner"}, HTTP_HX_REQUEST="true")
    body = response.content.decode()
    assert response.status_code == 200
    assert 'id="search-results"' in body and "<html" not in body
    assert "742 Cuddy" in body


def test_search_full_page(client, catalog):
    response = client.get(reverse("catalog:search"), {"q": "nieistnieje"})
    assert response.status_code == 200
    assert "<html" in response.content.decode()


def test_unpublished_model_404(client, catalog):
    model = catalog["model"]
    model.is_published = False
    model.save()
    assert client.get(model.get_absolute_url()).status_code == 404


def test_model_page_shows_variant_label(client, catalog):
    body = client.get(catalog["model"].get_absolute_url()).content.decode()
    assert "Teak (03) / Black (01)" in body
    assert "P3" in body and "S2" in body and "VENDECK" in body


def test_catalog_shows_alternative_materials(client, catalog):
    html = client.get(reverse("catalog:brands")).content.decode()
    for name in ("Esthec", "Sikafloor", "Teak naturalny", "EVADEK"):
        assert name in html
    assert f"{reverse('leads:quote')}?material=esthec" in html
    assert "https://evadek.pl/" in html


def test_model_page_links_materials_to_quote(client, catalog):
    model = catalog["model"]
    html = client.get(model.get_absolute_url()).content.decode()
    assert f"{reverse('leads:quote')}?model={model.pk}&amp;material=sikafloor" in html
    assert f"{reverse('leads:quote')}?model={model.pk}&amp;material=evadek" in html


def test_english_catalog_materials_quote_link(client, catalog):
    with translation.override("en"):
        url, quote_url = reverse("catalog:brands"), reverse("leads:quote")
    html = client.get(url).content.decode()
    assert "Other decking materials" in html and f"{quote_url}?material=teak" in html
