"""Katalog: marka łodzi → model łodzi → pokłady. Źródłem prawdy jest fabo (zasilanie przez API)."""

from django.db import models

from common.models import TimeStampedModel

from .managers import BoatBrandQuerySet, BoatModelQuerySet, DeckQuerySet


class BoatBrand(TimeStampedModel):
    external_id = models.CharField("ID w fabo", max_length=64, unique=True)
    name = models.CharField("Nazwa", max_length=120)
    slug = models.SlugField("Slug", max_length=140, unique=True)
    logo = models.ImageField("Logo", upload_to="catalog/brands/", blank=True)
    is_published = models.BooleanField("Opublikowana", default=True)

    objects = BoatBrandQuerySet.as_manager()

    class Meta:
        ordering = ("name",)
        verbose_name = "Marka łodzi"
        verbose_name_plural = "Marki łodzi"

    def __str__(self):
        return self.name


class BoatModel(TimeStampedModel):
    external_id = models.CharField("ID w fabo", max_length=64, unique=True)
    brand = models.ForeignKey(BoatBrand, on_delete=models.PROTECT, related_name="boat_models", verbose_name="Marka")
    name = models.CharField("Nazwa modelu", max_length=160)
    slug = models.SlugField("Slug", max_length=180)
    year_from = models.PositiveSmallIntegerField("Rok od", null=True, blank=True)
    year_to = models.PositiveSmallIntegerField("Rok do", null=True, blank=True)
    description = models.TextField("Opis", blank=True)
    is_published = models.BooleanField("Opublikowany", default=True)

    objects = BoatModelQuerySet.as_manager()

    class Meta:
        ordering = ("brand__name", "name")
        verbose_name = "Model łodzi"
        verbose_name_plural = "Modele łodzi"
        constraints = [models.UniqueConstraint(fields=["brand", "slug"], name="catalog_boatmodel_brand_slug_uniq")]

    def __str__(self):
        return f"{self.brand.name} {self.name}"

    @property
    def years_label(self) -> str:
        if self.year_from and self.year_to:
            return f"{self.year_from}–{self.year_to}"
        if self.year_from:
            return f"{self.year_from}+"
        return ""


class Deck(TimeStampedModel):
    """Pokład z fabo (Product typu „pokład”) dla modelu łodzi, z wariantami (kolor × wzór × styl). Bez cen."""

    external_id = models.CharField("ID w fabo", max_length=64, unique=True)
    boat_model = models.ForeignKey(
        BoatModel, on_delete=models.PROTECT, related_name="decks", verbose_name="Model łodzi"
    )
    name = models.CharField("Nazwa", max_length=200)
    description = models.TextField("Opis", blank=True)
    position = models.PositiveIntegerField("Kolejność", default=0)
    is_published = models.BooleanField("Opublikowany", default=True)
    fabo_updated_at = models.DateTimeField("Zmieniony w fabo", null=True, blank=True)

    objects = DeckQuerySet.as_manager()

    class Meta:
        ordering = ("position", "name")
        verbose_name = "Pokład"
        verbose_name_plural = "Pokłady"

    def __str__(self):
        return self.name

    def _images(self) -> list:
        images = getattr(self, "prefetched_images", None)
        return list(self.images.all()) if images is None else images

    def _variants(self) -> list:
        variants = getattr(self, "published_variants", None)
        return list(self.variants.filter(is_published=True)) if variants is None else variants

    @property
    def cover_image(self):
        """Grafika pierwszego opublikowanego wariantu, inaczej pierwsze zdjęcie realizacji."""
        renders = [render for _, render in self.variant_renders if render]
        return (renders or self.realization_images or [None])[0]

    @property
    def variant_renders(self) -> list[tuple]:
        """Pary (wariant, grafika wzoru lub None) dla opublikowanych wariantów, w kolejności wariantów."""
        renders = {}
        for img in self._images():
            if img.kind == DeckImage.Kind.PATTERN_RENDER and img.variant_id:
                renders.setdefault(img.variant_id, img)
        return [(variant, renders.get(variant.pk)) for variant in self._variants()]

    @property
    def realization_images(self) -> list:
        return [img for img in self._images() if img.kind == DeckImage.Kind.REALIZATION]

    @property
    def color_maps(self) -> list:
        """Mapy kolorów wzorów, które ma któryś z opublikowanych wariantów."""
        patterns = {variant.pattern for variant in self._variants()}
        return [img for img in self._images() if img.kind == DeckImage.Kind.COLOR_MAP and img.pattern in patterns]

    @property
    def deck_brand_labels(self) -> list[str]:
        """Marki pokładu z opublikowanych wariantów (filtr „Marka pokładu”)."""
        return sorted({variant.get_deck_brand_display() for variant in self._variants()})


class DeckVariant(TimeStampedModel):
    """Wariant pokładu: kolory pianki, wzór i styl frezowania w zapisie marki (np. Teak (03) / Black (01) · P3 · S2)."""

    class DeckBrand(models.TextChoices):
        # Nazwy marek wersalikami (tone of voice), widoczne dla klienta
        VENDECK = "vendeck", "VENDECK"
        EVADEK = "evadek", "EVADEK"

    deck = models.ForeignKey(Deck, on_delete=models.CASCADE, related_name="variants", verbose_name="Pokład")
    external_id = models.CharField("ID w fabo", max_length=64)
    deck_brand = models.CharField("Marka pokładu", max_length=16, choices=DeckBrand.choices, default=DeckBrand.VENDECK)
    top_color_code = models.CharField("Kod koloru wierzchniego", max_length=8, blank=True)
    top_color_name = models.CharField("Kolor wierzchni", max_length=60, blank=True)
    top_color_hex = models.CharField("Kolor wierzchni (hex)", max_length=7, blank=True)
    bottom_color_code = models.CharField("Kod koloru spodniego", max_length=8, blank=True)
    bottom_color_name = models.CharField("Kolor spodni", max_length=60, blank=True)
    bottom_color_hex = models.CharField("Kolor spodni (hex)", max_length=7, blank=True)
    pattern = models.CharField("Wzór", max_length=120, blank=True)
    style = models.CharField("Styl frezowania", max_length=120, blank=True)
    position = models.PositiveIntegerField("Kolejność", default=0)
    is_published = models.BooleanField("Opublikowany", default=True)

    class Meta:
        ordering = ("position", "pk")
        verbose_name = "Wariant pokładu"
        verbose_name_plural = "Warianty pokładów"
        constraints = [
            models.UniqueConstraint(fields=["deck", "external_id"], name="catalog_deckvariant_deck_external_uniq"),
        ]

    def __str__(self):
        return self.label

    @staticmethod
    def _color_label(name: str, code: str) -> str:
        if name and code:
            return f"{name} ({code})"
        return name or code

    @property
    def colors_label(self) -> str:
        """Kolory w zapisie marki: „Teak (03) / Black (01)”."""
        parts = [
            self._color_label(self.top_color_name, self.top_color_code),
            self._color_label(self.bottom_color_name, self.bottom_color_code),
        ]
        return " / ".join(part for part in parts if part)

    @property
    def label(self) -> str:
        """Pełny zapis marki: „VENDECK · Teak (03) / Black (01) · P3 · S2”."""
        parts = [self.get_deck_brand_display(), self.colors_label, self.pattern, self.style]
        return " · ".join(part for part in parts if part)


def deck_image_upload_to(instance, filename):
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    return f"catalog/decks/{instance.deck.external_id}/{instance.external_id}.{extension}"


class DeckImage(TimeStampedModel):
    class Kind(models.TextChoices):
        PATTERN_RENDER = "pattern_render", "Grafika wzoru"
        REALIZATION = "realization", "Zdjęcie realizacji"
        COLOR_MAP = "color_map", "Mapa kolorów"

    deck = models.ForeignKey(Deck, on_delete=models.CASCADE, related_name="images", verbose_name="Pokład")
    variant = models.ForeignKey(
        DeckVariant,
        on_delete=models.CASCADE,
        related_name="images",
        null=True,
        blank=True,
        verbose_name="Wariant",
        help_text="Wariant, którego wzór przedstawia grafika (tylko grafika wzoru).",
    )
    external_id = models.CharField("ID w fabo", max_length=64)
    image = models.ImageField("Plik", upload_to=deck_image_upload_to)
    kind = models.CharField("Rodzaj", max_length=20, choices=Kind.choices, default=Kind.PATTERN_RENDER)
    pattern = models.CharField(
        "Wzór",
        max_length=120,
        blank=True,
        help_text="Wzór, którego dotyczy mapa kolorów, np. P3 (tylko mapa kolorów).",
    )
    position = models.PositiveIntegerField("Kolejność", default=0)

    class Meta:
        ordering = ("kind", "position", "pk")
        verbose_name = "Grafika pokładu"
        verbose_name_plural = "Grafiki pokładów"
        constraints = [
            models.UniqueConstraint(fields=["deck", "external_id"], name="catalog_deckimage_deck_external_uniq"),
            models.UniqueConstraint(
                fields=["deck", "pattern"],
                condition=models.Q(kind="color_map"),
                name="catalog_deckimage_deck_pattern_map_uniq",
            ),
        ]

    def __str__(self):
        return f"{self.deck} — {self.get_kind_display()} {self.external_id}"
