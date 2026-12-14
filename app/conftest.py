"""Wspólne fixtures pytest."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient
from rest_framework_api_key.models import APIKey


@pytest.fixture(autouse=True)
def _media_dirs(settings, tmp_path):
    """Pliki testowe w katalogu tymczasowym (publiczne i prywatne)."""
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.PRIVATE_MEDIA_ROOT = tmp_path / "private"
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": tmp_path / "media"},
        },
        "private": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": tmp_path / "private", "base_url": None},
        },
    }


@pytest.fixture(autouse=True)
def _default_language():
    """Aktywny język wątku przecieka między testami (reverse() w teście) — zawsze start od PL."""
    from django.utils import translation

    translation.activate("pl")
    yield
    translation.deactivate()


@pytest.fixture
def on_commit(django_capture_on_commit_callbacks):
    """Wykonuje callbacki transaction.on_commit (taski Celery, usuwanie plików)."""
    return lambda: django_capture_on_commit_callbacks(execute=True)


@pytest.fixture(autouse=True)
def _clear_cache():
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


def make_image_bytes(*, fmt="JPEG", size=(1200, 800), exif_gps=False) -> bytes:
    image = Image.new("RGB", size, (200, 120, 40))
    buffer = io.BytesIO()
    kwargs = {}
    if exif_gps:
        exif = Image.Exif()
        exif[0x010F] = "TestCam"  # Make
        exif[0x8825] = {1: "N", 2: (52.0, 13.0, 0.0)}  # GPSInfo
        kwargs["exif"] = exif
    image.save(buffer, format=fmt, **kwargs)
    return buffer.getvalue()


@pytest.fixture
def image_file():
    def _make(name="photo.jpg", **kwargs):
        fmt = "PNG" if name.lower().endswith(".png") else "JPEG"
        return SimpleUploadedFile(name, make_image_bytes(fmt=fmt, **kwargs), content_type=f"image/{fmt.lower()}")

    return _make


@pytest.fixture
def api_client(db):
    _, key = APIKey.objects.create_key(name="fabo-test")
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Api-Key {key}")
    return client


@pytest.fixture
def build_key(db):
    from apps.api.models import BuildAPIKey

    key_obj, key = BuildAPIKey.objects.create_key(name="build-test")
    key_obj.raw = key
    return key_obj


@pytest.fixture
def build_client(build_key):
    """Klient API buildu vendeck.com (klucz BuildAPIKey)."""
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Api-Key {build_key.raw}")
    return client


@pytest.fixture
def catalog(db):
    """Marka + model + pokład opublikowane."""
    from apps.catalog.services import upsert_boat_brand, upsert_boat_model, upsert_deck

    brand, _ = upsert_boat_brand(external_id="b1", name="Bayliner")
    boat_model, _ = upsert_boat_model(
        external_id="m1", brand_external_id="b1", name="742 Cuddy", description_pl="Opis PL"
    )
    deck, _, _ = upsert_deck(
        external_id="d1",
        boat_model_external_id="m1",
        name_pl="Pokład teak szary",
        name_en="Grey teak deck",
        variants=[
            {
                "external_id": "v1",
                "deck_brand": "vendeck",
                "top_color_code": "03",
                "top_color_name": "Teak",
                "top_color_hex": "#876345",
                "bottom_color_code": "01",
                "bottom_color_name": "Black",
                "bottom_color_hex": "#232320",
                "pattern": "P3",
                "style": "S2",
            }
        ],
    )
    return {"brand": brand, "model": boat_model, "deck": deck}
