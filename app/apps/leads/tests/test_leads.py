import pytest
from django.core import mail
from django.urls import reverse
from django.utils import translation
from PIL import Image

from apps.leads.models import ScanLead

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
    }
    data.update(extra)
    return data


def test_lead_form_get(client, catalog):
    response = client.get(reverse("leads:create"), {"deck": catalog["deck"].pk})
    assert response.status_code == 200
    assert "Pokład teak szary" in response.content.decode()


def test_lead_submit_with_photos(client, image_file, settings, on_commit):
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    photos = [image_file("a.jpg", size=(4000, 3000), exif_gps=True), image_file("b.png")]
    with on_commit():
        response = client.post(reverse("leads:create"), {**_payload(), "photos": photos})
    assert response.status_code == 302, response.content.decode()[:2000]
    assert response.url == reverse("leads:thanks")

    lead = ScanLead.objects.get()
    assert lead.consent_at and lead.language == "pl" and lead.status == ScanLead.Status.NEW
    assert lead.photos.count() == 2
    assert lead.photos_ready_at is not None  # po obróbce lead widoczny w API

    # Celery eager: zdjęcia znormalizowane (JPEG, max 2560 px, bez EXIF)
    for photo in lead.photos.all():
        with Image.open(photo.image.path) as img:
            assert img.format == "JPEG"
            assert max(img.size) <= settings.IMAGE_MAX_SIDE
            assert not img.getexif()

    assert len(mail.outbox) == 2
    assert mail.outbox[0].to == ["anna@example.com"]
    assert mail.outbox[1].to == ["biuro@example.com"]

    assert client.get(reverse("leads:thanks")).status_code == 200


def test_lead_form_available_in_english(client):
    """Formularz działa też w EN (wycena; skanowanie decydujemy po zgłoszeniu) — kraj bez podpowiedzi."""
    with translation.override("en"):
        quote_url, thanks_url = reverse("leads:quote"), reverse("leads:thanks")
    assert quote_url == "/en/quote/"
    response = client.get(quote_url)
    assert response.status_code == 200
    assert "Ask for a deck quote" in response.content.decode()
    payload = _payload(street="", postal_code="", city="", country="")
    response = client.post(quote_url, payload)
    assert response.status_code == 302 and response.url == thanks_url
    lead = ScanLead.objects.get()
    assert lead.language == "en" and lead.kind == ScanLead.Kind.QUOTE


def test_english_pages_hide_scan_links(client):
    html = client.get("/en/").content.decode()
    assert "/en/scan/" not in html
    assert "https://vendeck.com/en/contact/" in html


def test_lead_with_address_is_scan(client):
    client.post(reverse("leads:create"), _payload(country="Niemcy"))
    lead = ScanLead.objects.get()
    assert lead.kind == ScanLead.Kind.SCAN and lead.country == "Niemcy"


def test_lead_without_address_is_quote(client, on_commit):
    with on_commit():
        response = client.post(reverse("leads:create"), _payload(street="", postal_code="", city="", material="esthec"))
    assert response.status_code == 302
    lead = ScanLead.objects.get()
    assert lead.kind == ScanLead.Kind.QUOTE and lead.material == "esthec"
    assert lead.country == ""  # bez adresu nie zapisujemy kraju
    assert "wycen" in mail.outbox[0].subject
    assert "Esthec" in mail.outbox[0].body
    assert "Przygotujemy wycenę" in client.get(reverse("leads:thanks")).content.decode()


def test_lead_pin_without_address_is_scan(client):
    client.post(
        reverse("leads:quote"),
        _payload(street="", postal_code="", city="", latitude="54.5", longitude="18.5", location_source="pin"),
    )
    assert ScanLead.objects.get().kind == ScanLead.Kind.SCAN


def test_lead_partial_address_rejected(client):
    response = client.post(reverse("leads:create"), _payload(street="", postal_code=""))
    assert response.status_code == 400
    assert "Uzupełnij adres" in response.content.decode()
    assert not ScanLead.objects.exists()


def test_lead_unknown_material_rejected(client):
    response = client.post(reverse("leads:create"), _payload(material="drewno"))
    assert response.status_code == 400


def test_quote_form_prefills_material_and_model(client, catalog):
    response = client.get(reverse("leads:quote"), {"model": catalog["model"].pk, "material": "teak"})
    form = response.context["form"]
    assert form.initial == {"material": "teak", "boat_model": catalog["model"].pk}
    assert response.context["mode"] == "quote"
    assert client.get(reverse("leads:quote"), {"material": "zle"}).context["form"].initial == {}


def test_lead_confirmation_reply_to(client, settings, on_commit):
    settings.LEAD_REPLY_TO = ["obsluga@example.com"]
    with on_commit():
        client.post(reverse("leads:create"), _payload())
    assert mail.outbox[0].reply_to == ["obsluga@example.com"]
    assert "fabostore" not in mail.outbox[0].body and "VENDECK" in mail.outbox[0].body


def test_lead_requires_boat_and_consent(client):
    response = client.post(reverse("leads:create"), _payload(boat_brand_name="", boat_model_name="", consent_rodo=""))
    assert response.status_code == 400
    assert not ScanLead.objects.exists()


def test_lead_selected_from_catalog(client, catalog):
    response = client.post(
        reverse("leads:create"),
        _payload(boat_brand_name="", boat_model_name="", boat_model=catalog["model"].pk, deck=catalog["deck"].pk),
    )
    assert response.status_code == 302
    lead = ScanLead.objects.get()
    assert lead.deck == catalog["deck"]
    assert lead.boat_brand_name == "Bayliner"


def test_honeypot_discards(client):
    response = client.post(reverse("leads:create"), _payload(website="http://spam"))
    assert response.status_code == 302
    assert not ScanLead.objects.exists()


def test_rate_limit(client, settings):
    settings.LEAD_RATE_LIMIT_COUNT = 2
    for _ in range(2):
        assert client.post(reverse("leads:create"), _payload()).status_code == 302
    response = client.post(reverse("leads:create"), _payload())
    assert response.status_code == 400
    assert ScanLead.objects.count() == 2


def test_rejects_non_image(client):
    from django.core.files.uploadedfile import SimpleUploadedFile

    fake = SimpleUploadedFile("x.jpg", b"not an image", content_type="image/jpeg")
    response = client.post(reverse("leads:create"), {**_payload(), "photos": [fake]})
    assert response.status_code == 400
    assert not ScanLead.objects.exists()


def test_thanks_requires_submission(client):
    assert client.get(reverse("leads:thanks")).status_code == 302


def test_lead_with_gps_location(client):
    response = client.post(
        reverse("leads:create"),
        _payload(
            latitude="54.3520251234", longitude="18.6466384567", location_source="gps", location_accuracy_m="12.7"
        ),
    )
    assert response.status_code == 302
    lead = ScanLead.objects.get()
    assert str(lead.latitude) == "54.352025" and str(lead.longitude) == "18.646638"
    assert lead.location_source == ScanLead.LocationSource.GPS
    assert lead.location_accuracy_m == 13
    assert "openstreetmap.org" in lead.map_url


def test_lead_pin_without_source_defaults_to_pin(client):
    client.post(reverse("leads:create"), _payload(latitude="53.8", longitude="21.5", location_accuracy_m="40"))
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
    response = client.post(reverse("leads:create"), _payload(**extra))
    assert response.status_code == 302
    lead = ScanLead.objects.get()
    assert lead.latitude is None and lead.longitude is None
    assert lead.location_source == ScanLead.LocationSource.NONE


def test_lead_form_contains_map(client):
    body = client.get(reverse("leads:create")).content.decode()
    assert "location-picker-config" in body
    assert "tile.openstreetmap.org" in body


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


def test_lead_full_name_is_split(client):
    client.post(reverse("leads:create"), _payload(full_name="  Anna   Maria  Nowak-Kowalska "))
    lead = ScanLead.objects.get()
    assert (lead.first_name, lead.last_name) == ("Anna", "Maria Nowak-Kowalska")
    client.post(reverse("leads:create"), _payload(full_name="Cher"))
    lead = ScanLead.objects.order_by("-pk").first()
    assert (lead.first_name, lead.last_name) == ("Cher", "")


def test_lead_requires_email_or_phone(client):
    response = client.post(reverse("leads:create"), _payload(email="", phone=""))
    assert response.status_code == 400
    assert "wystarczy jedno" in response.content.decode()
    assert not ScanLead.objects.exists()


def test_lead_phone_only_skips_customer_email(client, settings, on_commit):
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    with on_commit():
        response = client.post(reverse("leads:quote"), _payload(email=""))
    assert response.status_code == 302
    assert [message.to for message in mail.outbox] == [["biuro@example.com"]]
    assert "E-mail: —" in mail.outbox[0].body and "Anna Nowak" in mail.outbox[0].subject
    html = client.get(reverse("leads:thanks")).content.decode()
    assert "Potwierdzenie wysłaliśmy" not in html


def test_lead_form_scan_card_state(client):
    """Tryb wyceny: karta skanowania zwinięta; tryb skanowania: rozwinięta."""
    assert client.get(reverse("leads:quote")).context["lead_form_config"]["scanOpen"] is False
    assert client.get(reverse("leads:create")).context["lead_form_config"]["scanOpen"] is True
    response = client.post(reverse("leads:quote"), _payload(postal_code=""))
    assert response.status_code == 400 and response.context["lead_form_config"]["scanOpen"] is True
