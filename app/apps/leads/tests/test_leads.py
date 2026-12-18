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


# --- Zamówienie produktu (pole ``product``): bez łodzi, adres wymagany ---


def _order(**extra):
    data = _payload(product="primer-3m", quantity="2", boat_brand_name="", boat_model_name="")
    data.update(extra)
    return data


def test_product_order_creates_order_lead(client, settings, on_commit):
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    with on_commit():
        response = _post(client, _order())
    assert response.status_code == 201
    assert response.json() == {"ok": True, "kind": "order", "topic": "general", "has_email": True}
    lead = ScanLead.objects.get()
    assert lead.kind == ScanLead.Kind.ORDER
    assert (lead.product, lead.quantity, lead.boat_model_id, lead.boat_label) == ("primer-3m", 2, None, "")
    assert lead.address_label == "Morska 5, 81-001 Gdynia, Polska"
    client_mail, team_mail = mail.outbox
    assert client_mail.subject == "Potwierdzenie zamówienia produktu"
    assert "odezwiemy się w sprawie zamówienia" in client_mail.body
    assert "Produkt: 3M Primer 94" in client_mail.body and "Ilość: 2" in client_mail.body
    assert "Adres dostawy: Morska 5, 81-001 Gdynia, Polska" in client_mail.body
    assert "Łódź" not in client_mail.body and "rysunki" not in client_mail.body
    assert team_mail.subject == "Nowy lead (zamówienie produktu): Anna Nowak — 3M Primer 94 × 2"
    assert "Adres dostawy: Morska 5" in team_mail.body and "Ilość: 2" in team_mail.body


@pytest.mark.parametrize("missing", ["street", "postal_code", "city", "country"])
def test_product_order_requires_full_address(client, missing):
    response = _post(client, _order(**{missing: ""}))
    assert response.status_code == 400
    assert missing in response.json()
    assert not ScanLead.objects.exists()


def test_product_order_unknown_slug_needs_name(client):
    """Slug spoza listy historycznej wymaga nazwy produktu (T090)."""
    response = _post(client, _order(product="nie-ma"))
    assert response.status_code == 400 and "product_name" in response.json()


@pytest.mark.parametrize("slug", ["Nie ma", "nie_ma", "-nie-ma", "nie--ma", "x" * 41, "zażółć"])
def test_product_order_bad_slug_rejected(client, slug):
    response = _post(client, _order(product=slug, product_name="Produkt"))
    assert response.status_code == 400 and "product" in response.json()


def test_product_order_custom_product_with_variant(client, settings, on_commit):
    """Produkt ze strony: slug + nazwa PL + wariant; podsumowanie w notes, mail z nazwą i wariantem (T090)."""
    settings.LEAD_NOTIFY_EMAILS = ["biuro@example.com"]
    data = _order(
        product="fish-ruler",
        product_name="Miarka na ryby z pianki",
        product_variant="długość 50 cm",
        notes="Proszę o kontakt",
    )
    with on_commit():
        response = _post(client, data)
    assert response.status_code == 201 and response.json()["kind"] == "order"
    lead = ScanLead.objects.get()
    assert (lead.product, lead.product_name, lead.product_variant) == (
        "fish-ruler",
        "Miarka na ryby z pianki",
        "długość 50 cm",
    )
    assert lead.product_summary == "Miarka na ryby z pianki — długość 50 cm"
    assert lead.notes == "Proszę o kontakt\n\n[Produkt] Miarka na ryby z pianki — długość 50 cm"
    client_mail, team_mail = mail.outbox
    assert "Produkt: Miarka na ryby z pianki — długość 50 cm" in client_mail.body
    assert team_mail.subject.endswith("Miarka na ryby z pianki × 2")
    assert "Produkt: Miarka na ryby z pianki — długość 50 cm" in team_mail.body


def test_product_order_accepts_drawing_photos(client, image_file, on_commit):
    """Zamówienie produktu przyjmuje rysunek lub zdjęcie (opcjonalnie) z tymi samymi limitami co zdjęcia łodzi."""
    data = _order(
        product="boat-mat", product_name="Mata do łodzi", photos=[image_file("rysunek.jpg"), image_file("b.png")]
    )
    with on_commit():
        response = _post(client, data)
    assert response.status_code == 201, response.content
    lead = ScanLead.objects.get()
    assert lead.kind == ScanLead.Kind.ORDER
    assert lead.photos.count() == 2 and lead.photos_ready_at


def test_product_order_too_many_photos(client, image_file, settings):
    settings.LEAD_MAX_PHOTOS = 1
    response = _post(client, _order(photos=[image_file("a.jpg"), image_file("b.png")]))
    assert response.status_code == 400 and "photos" in response.json()
    assert not ScanLead.objects.exists()


def test_product_order_legacy_product_keeps_own_name(client):
    """Historyczny produkt: nazwę zna serwer, bez wpisu w notes; nazwa z żądania ignorowana."""
    _post(client, _order(product="primer-3m", product_name="Cokolwiek", notes=""))
    lead = ScanLead.objects.get()
    assert lead.product_name == "" and lead.product_name_pl == "3M Primer 94" and lead.notes == ""


def test_product_name_for_boat_only_with_foil(client):
    """Model łodzi nadal tylko przy folii, także dla produktów ze strony."""
    _post(client, _order(product="boat-mat", product_name="Mata", boat_model_name="Bayliner 742"))
    assert ScanLead.objects.get().boat_model_name == ""


@pytest.mark.parametrize("quantity", ["0", "1000", "", "abc"])
def test_product_order_quantity_validated(client, quantity):
    response = _post(client, _order(quantity=quantity))
    assert response.status_code == 400 and "quantity" in response.json()


def test_product_order_requires_email_or_phone(client):
    response = _post(client, _order(email="", phone=""))
    assert response.status_code == 400 and "wystarczy jedno" in response.content.decode()


def test_product_order_requires_consent(client):
    data = _order()
    del data["consent_rodo"]
    assert _post(client, data).status_code == 400


def test_product_order_boat_model_only_for_template_foil(client, on_commit):
    with on_commit():
        _post(client, _order(product="template-foil", boat_model_name="Bayliner 742"))
        _post(client, _order(product="solve", boat_model_name="Bayliner 742"))
    foil, solve = ScanLead.objects.order_by("pk")
    assert foil.boat_model_name == "Bayliner 742" and solve.boat_model_name == ""
    assert "Łódź: Bayliner 742" in mail.outbox[0].body
    assert "Łódź" not in mail.outbox[1].body


def test_product_order_in_other_languages(client, on_commit):
    with on_commit():
        _post(client, _order(product="template-foil"), lang="en")
        _post(client, _order(product="flat-fenders"), lang="cs")
    assert mail.outbox[0].subject == "Product order confirmation"
    assert "Product: Template foil" in mail.outbox[0].body and "Delivery address:" in mail.outbox[0].body
    assert mail.outbox[1].subject == "Potvrzení objednávky produktu"
    assert "Produkt: VENDECK FLAT FENDERS" in mail.outbox[1].body


def test_product_order_honeypot_pretends_success(client):
    response = _post(client, _order(website="http://spam"))
    assert response.status_code == 201 and response.json()["kind"] == "order"
    assert not ScanLead.objects.exists()


def test_order_ignores_boat_requirement_but_normal_lead_still_requires_it(client):
    assert _post(client, _order()).status_code == 201
    response = _post(client, _payload(boat_brand_name="", boat_model_name=""))
    assert response.status_code == 400
