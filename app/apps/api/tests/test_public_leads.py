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
    topics = {t["slug"]: t for t in data["topics"]}
    assert set(topics) == {"general", "sheets", "shipyard", "contact"}
    assert {"company_name", "sheet_color", "quantity", "country"} <= set(topics["sheets"]["required"])
    assert {"company_name", "boat_models", "country"} <= set(topics["shipyard"]["required"])
    assert {"notes", "full_name"} <= set(topics["contact"]["required"])
    assert "company_name" not in topics["contact"]["required"] + topics["contact"]["optional"]
    assert "website" not in topics["sheets"]["required"] + topics["sheets"]["optional"]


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
    assert response.json() == {"ok": True, "kind": "scan", "topic": "general", "has_email": True}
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


# --- tematy zapytań: arkusze i stocznia -----------------------------------------


def _sheets(**extra):
    data = {
        "topic": "sheets",
        "full_name": "Jan Kowalski",
        "company_name": "Stocznia Test",
        "email": "jan@example.com",
        "sheet_color": "52/01",
        "quantity": "12",
        "country": "Polska",
        "city": "Gdynia",
        "postal_code": "81-001",
        "consent_rodo": "on",
        "form_token": _token(),
    }
    data.update(extra)
    return data


def test_sheets_lead(client, settings, on_commit):
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    with on_commit():
        response = _post(client, _sheets(notes="Pilne"))
    assert response.status_code == 201, response.content
    assert response.json() == {"ok": True, "kind": "quote", "topic": "sheets", "has_email": True}
    lead = ScanLead.objects.get()
    assert (lead.kind, lead.topic, lead.company_name, lead.sheet_color, lead.quantity) == (
        "quote",
        "sheets",
        "Stocznia Test",
        "52/01",
        12,
    )
    # adres dostawy nie robi ze zgłoszenia skanowania; brak łodzi, mapy i materiału
    assert lead.city == "Gdynia" and not lead.has_location and not lead.boat_label and not lead.material
    # podsumowanie w notes dla fabo bez obsługi nowych pól
    assert lead.notes.startswith("Pilne") and "[Arkusze]" in lead.notes and "52/01" in lead.notes
    assert {m.to[0] for m in mail.outbox} == {"jan@example.com", "biuro@example.com"}
    client_mail = next(m for m in mail.outbox if m.to[0] == "jan@example.com")
    assert "arkusze" in client_mail.subject and "Stocznia Test" in client_mail.body
    assert "arkusze" in next(m for m in mail.outbox if m.to[0] == "biuro@example.com").subject


def test_sheets_advise_color_and_english_mail(client, on_commit):
    with on_commit():
        response = _post(client, _sheets(sheet_color="Advise", city="", postal_code="", country="Germany"), lang="en")
    assert response.status_code == 201
    lead = ScanLead.objects.get()
    assert lead.sheet_color == "advise" and lead.language == "en" and "doradźcie" in lead.notes
    assert "foam sheet" in mail.outbox[0].subject and "we will advise" in mail.outbox[0].body
    assert "Delivery: Germany" in mail.outbox[0].body  # sam kraj też jest dostawą


@pytest.mark.parametrize("missing", ["company_name", "sheet_color", "quantity", "country", "consent_rodo"])
def test_sheets_requires_fields(client, missing):
    response = _post(client, _sheets(**{missing: ""}))
    assert response.status_code == 400 and missing in response.json()
    assert not ScanLead.objects.exists()


def test_sheets_requires_contact_and_valid_quantity(client):
    assert "email" in _post(client, _sheets(email="")).json()
    assert "quantity" in _post(client, _sheets(quantity="0")).json()
    assert "quantity" in _post(client, _sheets(quantity="1000")).json()


def test_sheets_ignores_boat_street_and_photos(client, image_file):
    response = _post(client, _sheets(street="Morska 5", boat_model_name="X", photos=[image_file("a.jpg")]))
    assert response.status_code == 201, response.content
    lead = ScanLead.objects.get()
    assert not lead.street and not lead.boat_model_name and lead.photos.count() == 0


def test_shipyard_lead(client, on_commit):
    data = _sheets(topic="shipyard", boat_models="Model A — 20 szt., Model B — 8 szt.")
    for key in ("sheet_color", "quantity", "city", "postal_code"):
        data.pop(key)
    with on_commit():
        response = _post(client, data)
    assert response.status_code == 201, response.content
    assert response.json()["topic"] == "shipyard" and response.json()["kind"] == "quote"
    lead = ScanLead.objects.get()
    assert lead.boat_models.startswith("Model A") and lead.quantity is None and "[Stocznia]" in lead.notes
    assert "rysunki" in mail.outbox[0].body


def test_shipyard_requires_boat_models(client):
    data = _sheets(topic="shipyard")
    assert "boat_models" in _post(client, data).json()


def _contact(**extra):
    data = _sheets(topic="contact", notes="Dzień dobry, proszę o kontakt w sprawie pokładu.")
    for key in ("company_name", "sheet_color", "quantity", "country", "city", "postal_code"):
        data.pop(key, None)
    return {**data, **extra}


def test_contact_lead(client, settings, on_commit):
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    with on_commit():
        response = _post(client, _contact(street="Morska 5", boat_model_name="X", company_name="Firma"))
    assert response.status_code == 201, response.content
    assert response.json() == {"ok": True, "kind": "quote", "topic": "contact", "has_email": True}
    lead = ScanLead.objects.get()
    assert lead.topic == "contact" and lead.kind == "quote"
    # treść wiadomości w notes, bez doklejonego podsumowania; pola spoza kontraktu ignorowane
    assert lead.notes == "Dzień dobry, proszę o kontakt w sprawie pokładu."
    assert not lead.street and not lead.boat_model_name and not lead.company_name and not lead.country
    client_mail = next(m for m in mail.outbox if m.to[0] == "jan@example.com")
    assert "wiadomości" in client_mail.subject and "proszę o kontakt" in client_mail.body
    notify = next(m for m in mail.outbox if m.to[0] == "biuro@example.com")
    assert "kontaktowego" in notify.subject and "proszę o kontakt" in notify.body


def test_contact_english_mail(client, on_commit):
    with on_commit():
        response = _post(client, _contact(notes="Hello, please call me."), lang="en")
    assert response.status_code == 201
    assert "your message" in mail.outbox[0].subject.lower() and "Your message" in mail.outbox[0].body


@pytest.mark.parametrize("missing", ["notes", "full_name", "consent_rodo"])
def test_contact_requires_fields(client, missing):
    response = _post(client, _contact(**{missing: ""}))
    assert response.status_code == 400 and missing in response.json()
    assert not ScanLead.objects.exists()


def test_contact_requires_email_or_phone_and_limits_notes(client):
    assert "email" in _post(client, _contact(email="")).json()
    assert _post(client, _contact(email="", phone="600100200")).status_code == 201
    assert "notes" in _post(client, _contact(notes="x" * 2001)).json()


def test_unknown_topic(client):
    response = _post(client, _sheets(topic="xyz"))
    assert response.status_code == 400 and "topic" in response.json()


def test_product_wins_over_topic(client, on_commit):
    data = _payload(product="primer-3m", quantity="2", topic="sheets")
    with on_commit():
        response = _post(client, data)
    assert response.status_code == 201, response.content
    assert response.json()["kind"] == "order" and ScanLead.objects.get().topic == "general"


def test_bot_gets_topic_without_saving(client):
    response = _post(client, _sheets(website="http://spam"))
    assert response.status_code == 201
    assert response.json() == {"ok": True, "kind": "quote", "topic": "sheets", "has_email": True}
    assert not ScanLead.objects.exists()
