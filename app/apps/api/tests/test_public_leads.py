"""Publiczne API leadów (formularz skanowania i wyceny na vendeck.com)."""

import io
import time

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.leads.models import ScanLead
from apps.leads.services import make_form_token

pytestmark = pytest.mark.django_db

ORIGIN = "https://vendeck.com"


def _token(seconds_ago: float = 10) -> str:
    return make_form_token(issued_at=time.time() - seconds_ago)


def _payload(**extra):
    data = {
        "full_name": "Anna Nowak",
        "email": "anna@example.com",
        "phone": "600700800",
        "street": "Morska 5",
        "postal_code": "81-001",
        "city": "Gdynia",
        "country": "Polska",
        "boat_brand_name": "Sea Ray",
        "boat_model_name": "SPX 190",
        "consent_rodo": "on",
        "form_token": _token(),
    }
    data.update(extra)
    return data


def _post(client, data, *, lang=None, origin=ORIGIN, **extra):
    url = reverse("public_api:leads") + (f"?lang={lang}" if lang else "")
    headers = {"HTTP_ORIGIN": origin} if origin else {}
    return client.post(url, data, **headers, **extra)


# --- konfiguracja ---------------------------------------------------------------


def test_config(client):
    response = client.get(reverse("public_api:lead-config"), HTTP_ORIGIN=ORIGIN)
    data = response.json()
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"] and "ETag" not in response
    assert response["Access-Control-Allow-Origin"] == ORIGIN
    assert data["form_token"] and data["min_fill_seconds"] == 3
    assert data["scan_available"] is True and data["default_country"] == "Polska"
    assert data["max_photos"] == 10 and "heic" in data["photo_extensions"]
    assert [m["slug"] for m in data["materials"]][0] == "vendeck"
    assert data["map"]["tile_url"]


def test_config_english(client):
    data = client.get(reverse("public_api:lead-config"), {"lang": "en"}).json()
    assert data["scan_available"] is False and data["default_country"] == ""
    assert next(m for m in data["materials"] if m["slug"] == "teak")["name"] != "Teak naturalny"


def test_config_czech(client):
    data = client.get(reverse("public_api:lead-config"), {"lang": "cs"}).json()
    assert data["scan_available"] is False
    assert next(m for m in data["materials"] if m["slug"] == "teak")["name"] == "Přírodní teak"


# --- zapis ----------------------------------------------------------------------


def test_create_scan_lead_with_photos(client, image_file, settings, on_commit):
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    with on_commit():
        response = _post(client, {**_payload(), "photos": [image_file("a.jpg", exif_gps=True), image_file("b.png")]})
    assert response.status_code == 201, response.content
    assert response.json() == {"ok": True, "kind": "scan", "has_email": True}
    assert "no-store" in response["Cache-Control"]
    lead = ScanLead.objects.get()
    assert lead.kind == "scan" and lead.language == "pl" and lead.first_name == "Anna"
    assert lead.photos.count() == 2 and lead.photos_ready_at
    assert {m.to[0] for m in mail.outbox} == {"anna@example.com", "biuro@example.com"}


def test_create_quote_in_english(client, catalog, on_commit):
    deck = catalog["deck"]
    data = _payload(
        street="",
        postal_code="",
        city="",
        country="",
        boat_brand_name="",
        boat_model_name="",
        boat_model=catalog["model"].pk,
        deck=deck.pk,
    )
    with on_commit():
        response = _post(client, data, lang="en")
    assert response.status_code == 201
    assert response.json()["kind"] == "quote"
    lead = ScanLead.objects.get()
    assert lead.language == "en" and lead.deck == deck and lead.boat_brand_name == "Bayliner"
    assert mail.outbox[0].subject  # potwierdzenie w języku leada


def test_validation_errors_translated(client):
    response = _post(client, _payload(full_name="", email="", phone="", consent_rodo=""), lang="en")
    errors = response.json()
    assert response.status_code == 400
    assert {"full_name", "consent_rodo", "email"} <= set(errors)
    assert errors["full_name"] == ["This field is required."]
    assert not ScanLead.objects.exists()


def test_non_field_error(client):
    response = _post(client, _payload(boat_brand_name="", boat_model_name=""))
    assert response.status_code == 400
    assert "non_field_errors" in response.json()


# --- antyspam -------------------------------------------------------------------


def test_honeypot_fakes_success(client):
    response = _post(client, _payload(website="http://spam.example"))
    assert response.status_code == 201 and response.json()["ok"] is True
    assert not ScanLead.objects.exists()


def test_too_fast_fakes_success(client):
    response = _post(client, _payload(form_token=_token(seconds_ago=1)))
    assert response.status_code == 201
    assert not ScanLead.objects.exists()


@pytest.mark.parametrize("token", ["", "zly-token", "x" * 40])
def test_invalid_token(client, token):
    response = _post(client, _payload(form_token=token))
    assert response.status_code == 400 and "form_token" in response.json()
    assert not ScanLead.objects.exists()


def test_expired_token(client, settings):
    response = _post(client, _payload(form_token=_token(seconds_ago=settings.LEAD_FORM_TOKEN_MAX_AGE_SECONDS + 60)))
    assert response.status_code == 400 and "form_token" in response.json()


@pytest.mark.parametrize("origin", [None, "https://evil.example"])
def test_origin_required(client, origin):
    response = _post(client, _payload(), origin=origin)
    assert response.status_code == 403
    assert not ScanLead.objects.exists()


def test_rate_limit_per_ip(client, settings):
    settings.LEAD_RATE_LIMIT_COUNT = 2
    settings.LEAD_GLOBAL_LIMIT_PER_HOUR = 100
    assert _post(client, _payload()).status_code == 201
    assert _post(client, _payload()).status_code == 201
    response = _post(client, _payload())
    assert response.status_code == 429 and response["Retry-After"]
    assert ScanLead.objects.count() == 2


def test_global_limit_alerts_once(client, settings, on_commit):
    settings.LEAD_RATE_LIMIT_COUNT = 100
    settings.LEAD_GLOBAL_LIMIT_PER_HOUR = 1
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    assert _post(client, _payload(email="")).status_code == 201
    mail.outbox.clear()
    for ip in ("10.0.0.1", "10.0.0.2"):
        response = _post(client, _payload(), REMOTE_ADDR=ip)
        assert response.status_code == 429 and response["Retry-After"] == "3600"
    assert len(mail.outbox) == 1 and "limit" in mail.outbox[0].subject
    assert ScanLead.objects.count() == 1


def test_spam_counts_to_ip_limit(client, settings):
    settings.LEAD_RATE_LIMIT_COUNT = 1
    _post(client, _payload(website="x"))
    assert _post(client, _payload()).status_code == 429


# --- zdjęcia --------------------------------------------------------------------


def test_rejects_non_image(client):
    fake = SimpleUploadedFile("a.jpg", b"to nie jest obraz", content_type="image/jpeg")
    response = _post(client, {**_payload(), "photos": [fake]})
    assert response.status_code == 400 and "photos" in response.json()


def test_rejects_other_format_with_image_extension(client):
    buffer = io.BytesIO()
    Image.new("RGB", (10, 10)).save(buffer, format="GIF")
    gif = SimpleUploadedFile("a.jpg", buffer.getvalue(), content_type="image/jpeg")
    response = _post(client, {**_payload(), "photos": [gif]})
    assert response.status_code == 400 and "photos" in response.json()


def test_too_many_photos(client, image_file, settings):
    settings.LEAD_MAX_PHOTOS = 2
    response = _post(client, {**_payload(), "photos": [image_file(f"{i}.jpg", size=(20, 20)) for i in range(3)]})
    assert response.status_code == 400 and "photos" in response.json()
