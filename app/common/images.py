"""Walidacja i normalizacja zdjęć: HEIC → JPEG, obrót wg EXIF, zmniejszenie, usunięcie EXIF/GPS."""

from __future__ import annotations

import io
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

register_heif_opener()

ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "heic", "heif"}
# Format sprawdzany po zawartości (rozszerzenie można podmienić)
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "HEIF"}


def validate_image_upload(uploaded_file) -> None:
    """Sprawdza rozszerzenie, rozmiar i to, czy plik jest obrazem."""
    extension = Path(uploaded_file.name).suffix.lower().lstrip(".")
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError(_("Nieobsługiwany format pliku: %(ext)s."), params={"ext": extension or "?"})
    if uploaded_file.size > settings.UPLOAD_MAX_IMAGE_BYTES:
        raise ValidationError(
            _("Plik jest za duży (maks. %(mb)s MB)."),
            params={"mb": settings.UPLOAD_MAX_IMAGE_BYTES // (1024 * 1024)},
        )
    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            image_format = image.format
            image.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValidationError(_("Plik nie jest poprawnym obrazem.")) from exc
    finally:
        uploaded_file.seek(0)
    if image_format not in ALLOWED_IMAGE_FORMATS:
        raise ValidationError(_("Nieobsługiwany format pliku: %(ext)s."), params={"ext": (image_format or "?").lower()})


def normalize_image(source, *, max_side: int | None = None, quality: int = 85) -> ContentFile:
    """Zwraca JPEG bez metadanych, obrócony wg EXIF i zmniejszony do ``max_side``."""
    max_side = max_side or settings.IMAGE_MAX_SIDE
    with Image.open(source) as image:
        image = ImageOps.exif_transpose(image)
        if image.mode not in ("RGB", "L"):
            background = Image.new("RGB", image.size, (255, 255, 255))
            rgba = image.convert("RGBA")
            background.paste(rgba, mask=rgba.split()[-1])
            image = background
        elif image.mode == "L":
            image = image.convert("RGB")
        image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        # Nowy obraz zapisany bez exif= → EXIF/GPS nie trafia do pliku
        image.save(buffer, format="JPEG", quality=quality, optimize=True)
    return ContentFile(buffer.getvalue())
