"""Publiczne API dla vendeck.com: serializery tylko do odczytu.

Bez pól wewnętrznych (``external_id``, flagi publikacji, daty z fabo). ``id`` modelu i pokładu to ID w fabostore
(do formularza leada), nie ID z fabo. Pola tłumaczone w języku aktywnym
w widoku (``?lang=``), z fallbackiem EN → PL. Adresy grafik są bezwzględne.
"""

from types import SimpleNamespace

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers


@extend_schema_field(OpenApiTypes.URI)
class MediaUrlField(serializers.Field):
    """Bezwzględny URL pliku (``FieldFile``); pusty plik → ``null``."""

    def __init__(self, **kwargs):
        kwargs.setdefault("read_only", True)
        kwargs.setdefault("allow_null", True)
        super().__init__(**kwargs)

    def to_representation(self, value):
        if not value:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(value.url) if request else value.url


class BrandRefSerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()


class ColorSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    hex = serializers.CharField()


def _color(*, code: str, name: str, hex_value: str) -> dict | None:
    if not (code or name or hex_value):
        return None
    return {"code": code, "name": name, "hex": hex_value}


class DeckVariantSerializer(serializers.Serializer):
    """Wariant pokładu w zapisie marki. Instancja: ``SimpleNamespace(variant=…, render=…)``."""

    deck_brand = serializers.CharField(source="variant.deck_brand", help_text="vendeck / evadek")
    deck_brand_label = serializers.CharField(source="variant.get_deck_brand_display")
    label = serializers.CharField(source="variant.label", help_text="VENDECK · Teak (03) / Black (01) · P3 · S2")
    colors_label = serializers.CharField(source="variant.colors_label", help_text="Teak (03) / Black (01)")
    top_color = serializers.SerializerMethodField()
    bottom_color = serializers.SerializerMethodField()
    pattern = serializers.CharField(source="variant.pattern")
    style = serializers.CharField(source="variant.style")
    image = MediaUrlField(source="render.image", help_text="Grafika wzoru (raster z deformacją, z fabo)")

    @extend_schema_field(ColorSerializer(allow_null=True))
    def get_top_color(self, obj):
        v = obj.variant
        return _color(code=v.top_color_code, name=v.top_color_name, hex_value=v.top_color_hex)

    @extend_schema_field(ColorSerializer(allow_null=True))
    def get_bottom_color(self, obj):
        v = obj.variant
        return _color(code=v.bottom_color_code, name=v.bottom_color_name, hex_value=v.bottom_color_hex)


class DeckSerializer(serializers.Serializer):
    id = serializers.IntegerField(help_text="ID pokładu w fabostore — pole `deck` w formularzu leada")
    name = serializers.CharField()
    description = serializers.CharField()
    deck_brands = serializers.ListField(child=serializers.CharField(), source="deck_brand_labels")
    variants = serializers.SerializerMethodField()
    realization_images = serializers.SerializerMethodField()

    @extend_schema_field(DeckVariantSerializer(many=True))
    def get_variants(self, deck):
        items = [SimpleNamespace(variant=variant, render=render) for variant, render in deck.variant_renders]
        return DeckVariantSerializer(items, many=True, context=self.context).data

    @extend_schema_field(serializers.ListField(child=serializers.URLField()))
    def get_realization_images(self, deck):
        field = MediaUrlField()
        field.bind("image", self)
        return [field.to_representation(image.image) for image in deck.realization_images]


class BoatModelSummarySerializer(serializers.Serializer):
    """Model łodzi na liście (wyniki wyszukiwania, strona marki)."""

    id = serializers.IntegerField(help_text="ID modelu w fabostore — pole `boat_model` w formularzu leada")
    brand = BrandRefSerializer()
    name = serializers.CharField()
    slug = serializers.CharField()
    year_from = serializers.IntegerField(allow_null=True)
    year_to = serializers.IntegerField(allow_null=True)
    years = serializers.CharField(source="years_label")
    decks_count = serializers.SerializerMethodField()
    deck_brands = serializers.SerializerMethodField()
    thumbnail = serializers.SerializerMethodField()

    def get_decks_count(self, boat_model) -> int:
        return len(boat_model.published_decks)

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_deck_brands(self, boat_model):
        return sorted({label for deck in boat_model.published_decks for label in deck.deck_brand_labels})

    @extend_schema_field(OpenApiTypes.URI)
    def get_thumbnail(self, boat_model):
        for deck in boat_model.published_decks:
            cover = deck.cover_image
            if cover:
                field = MediaUrlField()
                field.bind("thumbnail", self)
                return field.to_representation(cover.image)
        return None


class BoatModelDetailSerializer(BoatModelSummarySerializer):
    description = serializers.CharField()
    decks = DeckSerializer(source="published_decks", many=True)


class BrandSerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()
    logo = MediaUrlField()
    models_count = serializers.IntegerField()


class BrandDetailSerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()
    logo = MediaUrlField()
    models = BoatModelSummarySerializer(source="published_models", many=True)


class CatalogBrandSerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()
    logo = MediaUrlField()
    models = BoatModelDetailSerializer(source="published_models", many=True)


class MaterialSerializer(serializers.Serializer):
    """Materiał alternatywny (informacja o usłudze, nie katalog z fabo)."""

    slug = serializers.CharField()
    name = serializers.CharField()
    maker = serializers.CharField()
    description = serializers.CharField()
    url = serializers.CharField()


class SearchResponseSerializer(serializers.Serializer):
    query = serializers.CharField()
    min_length = serializers.IntegerField()
    too_short = serializers.BooleanField()
    results = BoatModelSummarySerializer(many=True)


class BrandListResponseSerializer(serializers.Serializer):
    brands = BrandSerializer(many=True)


class BoatModelResponseSerializer(BoatModelDetailSerializer):
    materials = MaterialSerializer(many=True)


class CatalogResponseSerializer(serializers.Serializer):
    brands = CatalogBrandSerializer(many=True)
    materials = MaterialSerializer(many=True)
