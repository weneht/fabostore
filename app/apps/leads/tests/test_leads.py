"""Logika leadów (formularz, rodzaj, lokalizacja, e-maile, retencja) — przez publiczne API vendeck.com."""

import time

import pytest
from django.core import mail
from django.urls import reverse
from PIL import Image

from apps.leads.models import ScanLead
from apps.leads.services import make_form_token

pytestmark = pytest.mark.django_db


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
        "notes": "Pilne",
        "consent_rodo": "on",
        "form_token": make_form_token(issued_at=time.time() - 10),
    }
    data.update(extra)
    return data


def _post(client, data, *, lang=None):
    url = reverse("public_api:leads") + (f"?lang={lang}" if lang else "")
    return client.post(url, data, HTTP_ORIGIN="https://vendeck.com")


def test_photos_are_normalized(client, image_file, settings, on_commit):
    photos = [image_file("a.jpg", size=(4000, 3000), exif_gps=True), image_file("b.png")]
    with on_commit():
        response = _post(client, {**_payload(), "photos": photos})
    assert response.status_code == 201, response.content
    lead = ScanLead.objects.get()
    assert lead.consent_at and lead.status == ScanLead.Status.NEW
    assert lead.photos_ready_at is not None  # po obróbce lead widoczny w API
    # Celery eager: zdjęcia znormalizowane (JPEG, max 2560 px, bez EXIF)
    for photo in lead.photos.all():
        with Image.open(photo.image.path) as img:
            assert img.format == "JPEG"
            assert max(img.size) <= settings.IMAGE_MAX_SIDE
            assert not img.getexif()


def test_lead_with_address_is_scan(client):
    _post(client, _payload(country="Niemcy"))
    lead = ScanLead.objects.get()
    assert lead.kind == ScanLead.Kind.SCAN and lead.country == "Niemcy"


def test_lead_without_address_is_quote(client, on_commit):
    with on_commit():
        response = _post(client, _payload(street="", postal_code="", city="", material="esthec"))
    assert response.status_code == 201
    lead = ScanLead.objects.get()
    assert lead.kind == ScanLead.Kind.QUOTE and lead.material == "esthec"
    assert lead.country == ""  # bez adresu nie zapisujemy kraju
    assert "wycen" in mail.outbox[0].subject
    assert "Esthec" in mail.outbox[0].body


def test_lead_pin_without_address_is_scan(client):
    payload = _payload(street="", postal_code="", city="", latitude="54.5", longitude="18.5", location_source="pin")
    _post(client, payload)
    assert ScanLead.objects.get().kind == ScanLead.Kind.SCAN


def test_lead_partial_address_rejected(client):
    response = _post(client, _payload(street="", postal_code=""))
    assert response.status_code == 400
    assert "Uzupełnij adres" in response.content.decode()
    assert not ScanLead.objects.exists()


def test_lead_unknown_material_rejected(client):
    response = _post(client, _payload(material="drewno"))
    assert response.status_code == 400
    assert "material" in response.json()


def test_lead_confirmation_reply_to(client, settings, on_commit):
    settings.LEAD_REPLY_TO = ["obsluga@example.com"]
    with on_commit():
        _post(client, _payload())
    assert mail.outbox[0].reply_to == ["obsluga@example.com"]
    assert "fabostore" not in mail.outbox[0].body and "VENDECK" in mail.outbox[0].body


def test_lead_requires_consent(client):
    response = _post(client, _payload(consent_rodo=""))
    assert response.status_code == 400
    assert "consent_rodo" in response.json()
    assert not ScanLead.objects.exists()


def test_lead_with_gps_location(client):
    response = _post(
        client,
        _payload(
            latitude="54.3520251234", longitude="18.6466384567", location_source="gps", location_accuracy_m="12.7"
        ),
    )
    assert response.status_code == 201
    lead = ScanLead.objects.get()
    assert str(lead.latitude) == "54.352025" and str(lead.longitude) == "18.646638"
    assert lead.location_source == ScanLead.LocationSource.GPS
    assert lead.location_accuracy_m == 13
    assert "openstreetmap.org" in lead.map_url


def test_lead_pin_without_source_defaults_to_pin(client):
    _post(client, _payload(latitude="53.8", longitude="21.5", location_accuracy_m="40"))
    lead = ScanLead.objects.get()
    assert lead.location_source == ScanLead.LocationSource.PIN
    assert lead.location_accuracy_m is None


@pytest.mark.parametrize(
    "extra",
    [
        {"latitude": "54.3"},  # brak pary
        {"latitude": "95", "longitude": "18"},  # poza zakresem
        {"latitude": "", "longitude": "", "location_source": "gps"},
    ],
)
def test_lead_incomplete_location_is_ignored(client, extra):
    response = _post(client, _payload(**extra))
    assert response.status_code == 201
    lead = ScanLead.objects.get()
    assert lead.latitude is None and lead.longitude is None
    assert lead.location_source == ScanLead.LocationSource.NONE


def test_lead_full_name_is_split(client):
    _post(client, _payload(full_name="  Anna   Maria  Nowak-Kowalska "))
    lead = ScanLead.objects.get()
    assert (lead.first_name, lead.last_name) == ("Anna", "Maria Nowak-Kowalska")
    _post(client, _payload(full_name="Cher"))
    lead = ScanLead.objects.order_by("-pk").first()
    assert (lead.first_name, lead.last_name) == ("Cher", "")


def test_lead_requires_email_or_phone(client):
    response = _post(client, _payload(email="", phone=""))
    assert response.status_code == 400
    assert "wystarczy jedno" in response.content.decode()
    assert not ScanLead.objects.exists()


def test_lead_phone_only_skips_customer_email(client, settings, on_commit):
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    with on_commit():
        response = _post(client, _payload(email=""))
    assert response.status_code == 201 and response.json()["has_email"] is False
    assert [message.to for message in mail.outbox] == [["biuro@example.com"]]
    assert "E-mail: —" in mail.outbox[0].body and "Anna Nowak" in mail.outbox[0].subject


def test_purge_expired_leads(settings, on_commit):
    from datetime import timedelta

    from django.utils import timezone

    from apps.leads.models import DeletedLead
    from apps.leads.services import purge_expired_leads

    settings.PRIVACY_LEAD_RETENTION_YEARS = 3
    fields = {"first_name": "A", "last_name": "B", "email": "a@example.com", "phone": "1", "street": "S", "city": "C"}
    old = ScanLead.objects.create(**fields)
    fresh = ScanLead.objects.create(**fields)
    ScanLead.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=365 * 3 + 1))
    with on_commit():
        assert purge_expired_leads() == 1
    assert list(ScanLead.objects.values_list("pk", flat=True)) == [fresh.pk]
    assert DeletedLead.objects.get(public_id=old.public_id).reason == DeletedLead.Reason.RETENTION


@pytest.mark.parametrize(
    ("lang", "powitanie", "fragment_wyceny"),
    [
        ("pl", "Dzień dobry,\n", "odezwiemy się w sprawie wyceny"),
        ("cs", "Dobrý den,\n", "ozveme se vám ohledně nabídky"),
        ("en", "Hello Anna,\n", "get in touch about your quote"),
        ("de", "Guten Tag Anna,\n", "melden uns zu Ihrem Angebot"),
    ],
)
def test_lead_confirmation_greeting_and_quote_wording(client, on_commit, lang, powitanie, fragment_wyceny):
    """PL i CS: samo powitanie (imienia nie odmienimy); EN i DE: z imieniem. Wycena bez obietnicy gotowej wyceny."""
    with on_commit():
        _post(client, _payload(full_name="Anna Nowak", street="", postal_code="", city="", country=""), lang=lang)
    body = mail.outbox[0].body
    assert body.startswith(powitanie), body[:80]
    assert fragment_wyceny in body
    assert "VENDECK" in body
