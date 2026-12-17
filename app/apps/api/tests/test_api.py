import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import BoatBrand, BoatModel, Deck, DeckImage, DeckVariant
from apps.leads.models import DeletedLead, ScanLead, ScanLeadPhoto

pytestmark = pytest.mark.django_db


def test_requires_api_key(db):
    client = APIClient()
    response = client.put(reverse("api:boat-brand", args=["b1"]), {"name": "X"}, format="json")
    assert response.status_code == 403
    client.credentials(HTTP_AUTHORIZATION="Api-Key zly-klucz")
    assert client.get(reverse("api:leads")).status_code == 403


def test_brand_put_create_then_update(api_client):
    url = reverse("api:boat-brand", args=["b1"])
    response = api_client.put(url, {"name": "Bayliner"}, format="json")
    assert response.status_code == 201 and response.json()["created"] is True
    response = api_client.put(url, {"name": "Bayliner", "is_published": False}, format="json")
    assert response.status_code == 200
    assert BoatBrand.objects.get(external_id="b1").is_published is False


def test_deck_put_unknown_model_conflict(api_client):
    response = api_client.put(
        reverse("api:deck", args=["d1"]), {"boat_model_external_id": "x", "name_pl": "P"}, format="json"
    )
    assert response.status_code == 409


def test_deck_validation(api_client, catalog):
    response = api_client.put(
        reverse("api:deck", args=["d1"]),
        {
            "boat_model_external_id": "m1",
            "name_pl": "P",
            "variants": [{"external_id": "v1", "deck_brand": "vendeck", "top_color_hex": "red"}],
        },
        format="json",
    )
    assert response.status_code == 400
    assert "top_color_hex" in str(response.json()["variants"])


@pytest.mark.parametrize("brand", ["other", ""])
def test_deck_variant_brand_other_rejected(api_client, catalog, brand):
    response = api_client.put(
        reverse("api:deck", args=["d1"]),
        {"boat_model_external_id": "m1", "name_pl": "P", "variants": [{"external_id": "v1", "deck_brand": brand}]},
        format="json",
    )
    assert response.status_code == 400


def test_deck_variants_full_state(api_client, catalog, image_file):
    url = reverse("api:deck", args=["d1"])
    variant = {"deck_brand": "evadek", "top_color_code": "05", "pattern": "P1"}
    payload = {
        "boat_model_external_id": "m1",
        "name_pl": "P",
        "variants": [{"external_id": "v1", **variant}, {"external_id": "v2", **variant}],
    }
    assert api_client.put(url, payload, format="json").status_code == 200
    image_url = reverse("api:deck-image", args=["d1", "r2"])
    response = api_client.put(
        image_url,
        {"file": image_file("r.png"), "kind": "pattern_render", "variant_external_id": "v2"},
        format="multipart",
    )
    assert response.status_code == 201, response.content

    payload["variants"] = [{"external_id": "v1", **variant}]
    assert api_client.put(url, payload, format="json").status_code == 200
    assert list(DeckVariant.objects.values_list("external_id", flat=True)) == ["v1"]
    assert not DeckImage.objects.exists()  # grafika usuniętego wariantu znika razem z nim
    assert DeckVariant.objects.get().deck_brand == "evadek"

    payload["variants"] = [{"external_id": "v1", **variant}, {"external_id": "v1", **variant}]
    assert api_client.put(url, payload, format="json").status_code == 400


def test_deck_without_published_variant_is_hidden(api_client, catalog):
    url = reverse("api:deck", args=["d1"])
    api_client.put(url, {"boat_model_external_id": "m1", "name_pl": "P", "variants": []}, format="json")
    assert not Deck.objects.published().exists()
    assert not BoatModel.objects.published().exists()


def test_deck_delete_hides(api_client, catalog):
    response = api_client.delete(reverse("api:deck", args=["d1"]))
    assert response.status_code == 204
    assert Deck.objects.get(external_id="d1").is_published is False


def test_deck_image_upload_and_replace(api_client, catalog, image_file):
    url = reverse("api:deck-image", args=["d1", "img1"])
    render = {"file": image_file("render.png"), "kind": "pattern_render", "variant_external_id": "v1"}
    response = api_client.put(url, render, format="multipart")
    assert response.status_code == 201, response.content
    assert DeckImage.objects.get().variant.external_id == "v1"
    response = api_client.put(url, {"file": image_file("render2.png"), "kind": "realization"}, format="multipart")
    assert response.status_code == 200
    image = DeckImage.objects.get(deck__external_id="d1", external_id="img1")
    assert image.kind == "realization" and image.variant is None
    assert api_client.delete(url).status_code == 204
    assert not DeckImage.objects.exists()


def test_deck_image_variant_rules(api_client, catalog, image_file):
    url = reverse("api:deck-image", args=["d1", "img1"])
    response = api_client.put(url, {"file": image_file("r.png"), "kind": "pattern_render"}, format="multipart")
    assert response.status_code == 400 and "variant_external_id" in response.json()
    realization = {"file": image_file("r.png"), "kind": "realization", "variant_external_id": "v1"}
    assert api_client.put(url, realization, format="multipart").status_code == 400
    unknown = {"file": image_file("r.png"), "kind": "pattern_render", "variant_external_id": "nope"}
    assert api_client.put(url, unknown, format="multipart").status_code == 409


def test_catalog_bulk(api_client):
    payload = {
        "brands": [{"external_id": "b1", "name": "Sea Ray"}],
        "models": [{"external_id": "m1", "brand_external_id": "b1", "name": "SPX 190"}],
        "decks": [
            {
                "external_id": "d1",
                "boat_model_external_id": "m1",
                "name_pl": "Pokład",
                "name_en": "Deck",
                "variants": [{"external_id": "v1", "deck_brand": "vendeck", "pattern": "P3"}],
            }
        ],
    }
    response = api_client.post(reverse("api:catalog-bulk"), payload, format="json")
    assert response.status_code == 200, response.content
    assert response.json()["decks"]["created"] == 1
    assert DeckVariant.objects.get().pattern == "P3"


@pytest.fixture
def lead(db, image_file):
    lead = ScanLead.objects.create(
        first_name="Jan",
        last_name="Kowalski",
        email="jan@example.com",
        phone="500100200",
        street="Portowa 1",
        postal_code="80-001",
        city="Gdańsk",
        consent_rodo=True,
        boat_brand_name="Bayliner",
        boat_model_name="742",
        photos_ready_at=timezone.now(),
    )
    photo = ScanLeadPhoto(lead=lead, original_name="a.jpg")
    photo.image.save("a.jpg", image_file("a.jpg"), save=True)
    return lead


def test_leads_pull(api_client, lead):
    response = api_client.get(reverse("api:leads"))
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    item = data["results"][0]
    assert item["public_id"] == str(lead.public_id)
    assert len(item["photos"]) == 1
    assert item["location_source"] == "none" and item["latitude"] is None
    assert item["kind"] == "scan" and item["material"] == ""
    assert item["product"] == "" and item["quantity"] is None
    assert item["product_name"] == "" and item["product_variant"] == ""
    assert item["topic"] == "general" and item["company_name"] == "" and item["sheet_color"] == ""

    photo_response = api_client.get(item["photos"][0]["url"])
    assert photo_response.status_code == 200
    assert b"".join(photo_response.streaming_content)[:2] == b"\xff\xd8"


def test_lead_ack_deletes_lead_and_files(api_client, lead, settings, on_commit):
    photo = lead.photos.get()
    photo_path = settings.PRIVATE_MEDIA_ROOT / photo.image.name
    url = reverse("api:lead-ack", args=[lead.public_id])
    with on_commit():
        response = api_client.post(url, {"photo_ids": [photo.pk]}, format="json")
    assert response.status_code == 204
    assert not ScanLead.objects.exists() and not photo_path.exists()
    assert DeletedLead.objects.get(public_id=lead.public_id).reason == DeletedLead.Reason.ACKNOWLEDGED
    assert api_client.get(reverse("api:leads")).json()["count"] == 0
    # Ponowne ack (np. fabo nie dostało odpowiedzi) — bez błędu
    assert api_client.post(url, {"photo_ids": [photo.pk]}, format="json").status_code == 204


def test_lead_ack_photo_mismatch_keeps_lead(api_client, lead):
    photo = lead.photos.get()
    url = reverse("api:lead-ack", args=[lead.public_id])
    response = api_client.post(url, {"photo_ids": []}, format="json")
    assert response.status_code == 409
    assert response.json()["missing_photo_ids"] == [photo.pk]
    response = api_client.post(url, {"photo_ids": [photo.pk, 999999]}, format="json")
    assert response.status_code == 409 and response.json()["unexpected_photo_ids"] == [999999]
    assert ScanLead.objects.filter(pk=lead.pk).exists() and not DeletedLead.objects.exists()


def test_lead_ack_requires_photo_ids_and_known_lead(api_client, lead):
    assert api_client.post(reverse("api:lead-ack", args=[lead.public_id]), {}, format="json").status_code == 400
    unknown = reverse("api:lead-ack", args=["00000000-0000-0000-0000-000000000000"])
    assert api_client.post(unknown, {"photo_ids": []}, format="json").status_code == 404


def test_lead_hidden_until_photos_processed(api_client, lead):
    from apps.leads.tasks import process_lead_photos

    ScanLead.objects.filter(pk=lead.pk).update(photos_ready_at=None)
    photo = lead.photos.get()
    assert api_client.get(reverse("api:leads")).json()["count"] == 0
    assert api_client.get(reverse("api:lead", args=[lead.public_id])).status_code == 404
    assert api_client.get(reverse("api:lead-photo", args=[lead.public_id, photo.pk])).status_code == 404
    ack = api_client.post(reverse("api:lead-ack", args=[lead.public_id]), {"photo_ids": [photo.pk]}, format="json")
    assert ack.status_code == 404 and ScanLead.objects.filter(pk=lead.pk).exists()

    assert process_lead_photos(lead.pk) == 1
    assert api_client.get(reverse("api:leads")).json()["count"] == 1


def test_leads_invalid_status(api_client):
    assert api_client.get(reverse("api:leads"), {"status": "x"}).status_code == 400


def test_lead_delete_removes_files(api_client, lead, settings, on_commit):
    photo_path = settings.PRIVATE_MEDIA_ROOT / lead.photos.get().image.name
    assert photo_path.exists()
    with on_commit():
        response = api_client.delete(reverse("api:lead", args=[lead.public_id]))
    assert response.status_code == 204
    assert not ScanLead.objects.exists()
    assert not photo_path.exists()
    assert DeletedLead.objects.get(public_id=lead.public_id).reason == DeletedLead.Reason.REQUEST
    # Idempotentnie; nieznany lead → 404
    assert api_client.delete(reverse("api:lead", args=[lead.public_id])).status_code == 204
    assert api_client.delete(reverse("api:lead", args=["00000000-0000-0000-0000-000000000000"])).status_code == 404


def test_lead_photo_not_public(client, lead):
    photo = lead.photos.get()
    assert client.get(f"/media/{photo.image.name}").status_code == 404
    response = client.get(reverse("admin:leads_scanleadphoto_preview", args=[photo.pk]))
    assert response.status_code == 302 and response.url.startswith(reverse("admin:login"))


def test_lead_photo_preview_in_admin(admin_client, lead):
    photo = lead.photos.get()
    response = admin_client.get(reverse("admin:leads_scanleadphoto_preview", args=[photo.pk]))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("image/")
    assert (
        reverse("admin:leads_scanleadphoto_preview", args=[photo.pk])
        in admin_client.get(reverse("admin:leads_scanlead_change", args=[photo.lead.pk])).content.decode()
    )


def test_lead_photo_preview_requires_view_permission(client, lead, django_user_model):
    staff = django_user_model.objects.create_user(email="staff@example.com", password="x", is_staff=True)
    client.force_login(staff)
    response = client.get(reverse("admin:leads_scanleadphoto_preview", args=[lead.photos.get().pk]))
    assert response.status_code == 403


def test_schema_admin_only(client, admin_client):
    assert client.get(reverse("api:schema")).status_code in (302, 403)
    assert admin_client.get(reverse("api:schema")).status_code == 200


def test_throttle_ident_uses_proxy_address(rf):
    from rest_framework.throttling import AnonRateThrottle

    # NUM_PROXIES=1: podrobiony wpis klienta w X-Forwarded-For nie zmienia identyfikatora
    request = rf.get("/", HTTP_X_FORWARDED_FOR="1.2.3.4, 203.0.113.7", REMOTE_ADDR="172.18.0.5")
    assert AnonRateThrottle().get_ident(request) == "203.0.113.7"


def test_leads_pull_sheets_topic(api_client, db):
    ScanLead.objects.create(
        first_name="Jan",
        email="jan@example.com",
        consent_rodo=True,
        kind=ScanLead.Kind.QUOTE,
        topic=ScanLead.Topic.SHEETS,
        company_name="Stocznia Test",
        sheet_color="52/01",
        quantity=12,
        country="Polska",
        photos_ready_at=timezone.now(),
    )
    item = api_client.get(reverse("api:leads")).json()["results"][0]
    assert (item["kind"], item["topic"], item["company_name"], item["sheet_color"], item["quantity"]) == (
        "quote",
        "sheets",
        "Stocznia Test",
        "52/01",
        12,
    )
    assert item["boat_models"] == "" and item["photos"] == []


def test_leads_pull_product_name_for_custom_and_legacy(api_client):
    """Fabo dostaje nazwę PL: z zamówienia (produkt ze strony) i z serwera (historyczny, także stary lead bez nazwy)."""
    custom = ScanLead.objects.create(
        kind="order",
        first_name="A",
        last_name="B",
        email="a@example.com",
        consent_rodo=True,
        product="fish-ruler",
        product_name="Miarka na ryby z pianki",
        product_variant="50 cm",
        quantity=1,
    )
    legacy = ScanLead.objects.create(
        kind="order",
        first_name="C",
        last_name="D",
        email="c@example.com",
        consent_rodo=True,
        product="primer-3m",
        quantity=1,
    )
    for lead in (custom, legacy):
        lead.photos_ready_at = timezone.now()
        lead.save()
    items = {i["public_id"]: i for i in api_client.get(reverse("api:leads")).json()["results"]}
    assert items[str(custom.public_id)]["product_name"] == "Miarka na ryby z pianki"
    assert items[str(custom.public_id)]["product_variant"] == "50 cm"
    assert items[str(legacy.public_id)]["product_name"] == "3M Primer 94"
