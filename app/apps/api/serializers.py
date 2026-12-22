from django.urls import reverse
from rest_framework import serializers

from apps.catalog.models import DeckImage, DeckVariant
from apps.leads.models import ScanLead, ScanLeadPhoto
from common.images import is_lossless_image

HEX_COLOR_REGEX = r"^(#[0-9a-fA-F]{6})?$"


# --- Katalog (fabo → fabostore) ---------------------------------------------


class BoatBrandInSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    is_published = serializers.BooleanField(default=True)


class BoatModelInSerializer(serializers.Serializer):
    brand_external_id = serializers.CharField(max_length=64)
    name = serializers.CharField(max_length=160)
    year_from = serializers.IntegerField(required=False, allow_null=True, min_value=1900, max_value=2100)
    year_to = serializers.IntegerField(required=False, allow_null=True, min_value=1900, max_value=2100)
    description_pl = serializers.CharField(required=False, allow_blank=True, default="")
    description_en = serializers.CharField(required=False, allow_blank=True, default="")
    is_published = serializers.BooleanField(default=True)


class DeckVariantInSerializer(serializers.Serializer):
    external_id = serializers.CharField(max_length=64)
    deck_brand = serializers.ChoiceField(choices=DeckVariant.DeckBrand.choices)
    top_color_code = serializers.CharField(max_length=8, required=False, allow_blank=True, default="")
    top_color_name = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    top_color_hex = serializers.RegexField(HEX_COLOR_REGEX, required=False, allow_blank=True, default="")
    bottom_color_code = serializers.CharField(max_length=8, required=False, allow_blank=True, default="")
    bottom_color_name = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    bottom_color_hex = serializers.RegexField(HEX_COLOR_REGEX, required=False, allow_blank=True, default="")
    pattern = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    style = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    position = serializers.IntegerField(required=False, min_value=0, default=0)
    is_published = serializers.BooleanField(default=True)


class DeckInSerializer(serializers.Serializer):
    boat_model_external_id = serializers.CharField(max_length=64)
    name_pl = serializers.CharField(max_length=200)
    name_en = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    description_pl = serializers.CharField(required=False, allow_blank=True, default="")
    description_en = serializers.CharField(required=False, allow_blank=True, default="")
    position = serializers.IntegerField(required=False, min_value=0, default=0)
    is_published = serializers.BooleanField(default=True)
    updated_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    variants = DeckVariantInSerializer(
        many=True,
        required=False,
        default=list,
        help_text="Pełna lista wariantów; wariant nieobecny na liście jest usuwany razem ze swoimi grafikami.",
    )

    def validate_variants(self, value):
        ids = [item["external_id"] for item in value]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("Powtórzone external_id wariantu.")
        return value


class DeckImageInSerializer(serializers.Serializer):
    file = serializers.ImageField()
    kind = serializers.ChoiceField(choices=DeckImage.Kind.choices, default=DeckImage.Kind.PATTERN_RENDER)
    position = serializers.IntegerField(required=False, min_value=0, default=0)
    variant_external_id = serializers.CharField(
        max_length=64,
        required=False,
        allow_blank=True,
        default="",
        help_text="Wymagane dla grafiki wzoru (pattern_render); puste dla pozostałych.",
    )
    pattern = serializers.CharField(
        max_length=120,
        required=False,
        allow_blank=True,
        default="",
        help_text="Wymagane dla mapy kolorów (color_map), jak wzór wariantu, np. P3; puste dla pozostałych.",
    )

    def validate(self, attrs):
        is_map = attrs["kind"] == DeckImage.Kind.COLOR_MAP
        if is_map and not attrs["pattern"]:
            raise serializers.ValidationError({"pattern": "Mapa kolorów wymaga wzoru."})
        if not is_map and attrs["pattern"]:
            raise serializers.ValidationError({"pattern": "Wzór podaje się tylko dla mapy kolorów."})
        if is_map and not is_lossless_image(attrs["file"]):
            raise serializers.ValidationError({"file": "Mapa kolorów musi być bezstratna (PNG albo WebP lossless)."})
        is_render = attrs["kind"] == DeckImage.Kind.PATTERN_RENDER
        if is_render and not attrs["variant_external_id"]:
            raise serializers.ValidationError({"variant_external_id": "Grafika wzoru wymaga wariantu."})
        if not is_render and attrs["variant_external_id"]:
            raise serializers.ValidationError({"variant_external_id": "Tylko grafika wzoru należy do wariantu."})
        return attrs


class _BrandBulkItem(BoatBrandInSerializer):
    external_id = serializers.CharField(max_length=64)


class _ModelBulkItem(BoatModelInSerializer):
    external_id = serializers.CharField(max_length=64)


class _DeckBulkItem(DeckInSerializer):
    external_id = serializers.CharField(max_length=64)


class CatalogBulkSerializer(serializers.Serializer):
    brands = _BrandBulkItem(many=True, required=False, default=list)
    models = _ModelBulkItem(many=True, required=False, default=list)
    decks = _DeckBulkItem(many=True, required=False, default=list)


class UpsertResultSerializer(serializers.Serializer):
    external_id = serializers.CharField()
    created = serializers.BooleanField()
    skipped = serializers.BooleanField()


# --- Leady (fabo ← fabostore) -----------------------------------------------


class ScanLeadPhotoOutSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = ScanLeadPhoto
        fields = ("id", "original_name", "url", "created_at")

    def get_url(self, obj) -> str:
        path = reverse("api:lead-photo", kwargs={"public_id": obj.lead.public_id, "photo_id": obj.pk})
        request = self.context.get("request")
        return request.build_absolute_uri(path) if request else path


class LeadAckInSerializer(serializers.Serializer):
    photo_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=True,
        help_text="ID wszystkich zdjęć leada zapisanych w fabo (pusta lista, gdy lead nie ma zdjęć).",
    )


class LeadAckMismatchSerializer(serializers.Serializer):
    detail = serializers.CharField()
    missing_photo_ids = serializers.ListField(child=serializers.IntegerField())
    unexpected_photo_ids = serializers.ListField(child=serializers.IntegerField())


class ScanLeadOutSerializer(serializers.ModelSerializer):
    boat_model_external_id = serializers.CharField(source="boat_model.external_id", default=None)
    deck_external_id = serializers.CharField(source="deck.external_id", default=None)
    photos = ScanLeadPhotoOutSerializer(many=True)
    # Nazwa PL z zamówienia; dla leadów sprzed T090 — nazwa produktu historycznego (albo sam slug)
    product_name = serializers.CharField(source="product_name_pl", read_only=True)

    class Meta:
        model = ScanLead
        fields = (
            "public_id",
            "kind",
            "topic",
            "status",
            "created_at",
            "language",
            "first_name",
            "last_name",
            "email",
            "phone",
            "street",
            "postal_code",
            "city",
            "country",
            "latitude",
            "longitude",
            "location_source",
            "location_accuracy_m",
            "boat_brand_name",
            "boat_model_name",
            "boat_model_external_id",
            "deck_external_id",
            "material",
            "product",
            "product_name",
            "product_variant",
            "quantity",
            "company_name",
            "sheet_color",
            "boat_models",
            "notes",
            "consent_rodo",
            "consent_at",
            "photos",
        )
