"""Katalog w adminie jest tylko do odczytu — źródłem prawdy jest fabo. Edytowalna tylko publikacja."""

from django.contrib import admin
from django.utils.html import format_html

from .models import BoatBrand, BoatModel, Deck, DeckImage, DeckVariant


class ReadOnlyFromFaboMixin:
    editable_fields = ("is_published",)

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields if f.name not in self.editable_fields]


class DeckImageInline(admin.TabularInline):
    model = DeckImage
    extra = 0
    fields = ("preview", "kind", "variant", "pattern", "external_id", "position")
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="Podgląd")
    def preview(self, obj):
        if not obj.image:
            return "—"
        return format_html('<img src="{}" style="height:80px">', obj.image.url)


class DeckVariantInline(admin.TabularInline):
    model = DeckVariant
    extra = 0
    fields = ("label", "external_id", "position", "is_published")
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="Wariant")
    def label(self, obj):
        return obj.label


@admin.register(BoatBrand)
class BoatBrandAdmin(ReadOnlyFromFaboMixin, admin.ModelAdmin):
    list_display = ("name", "external_id", "is_published", "modified_at")
    list_filter = ("is_published",)
    list_editable = ("is_published",)
    search_fields = ("name", "external_id")


@admin.register(BoatModel)
class BoatModelAdmin(ReadOnlyFromFaboMixin, admin.ModelAdmin):
    list_display = ("name", "brand", "external_id", "is_published", "modified_at")
    list_filter = ("is_published", "brand")
    list_editable = ("is_published",)
    search_fields = ("name", "brand__name", "external_id")
    list_select_related = ("brand",)


@admin.register(Deck)
class DeckAdmin(ReadOnlyFromFaboMixin, admin.ModelAdmin):
    list_display = ("name", "boat_model", "external_id", "is_published", "fabo_updated_at")
    list_filter = ("is_published", "variants__deck_brand", "boat_model__brand")
    list_editable = ("is_published",)
    search_fields = ("name_pl", "name_en", "external_id", "boat_model__name")
    list_select_related = ("boat_model__brand",)
    inlines = (DeckVariantInline, DeckImageInline)
