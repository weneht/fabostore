from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils.html import format_html

from common.media import serve_private_file

from .models import DeletedLead, ScanLead, ScanLeadPhoto
from .services import delete_lead


class ScanLeadPhotoInline(admin.TabularInline):
    model = ScanLeadPhoto
    extra = 0
    fields = ("preview", "original_name", "created_at")
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="Podgląd")
    def preview(self, obj):
        url = reverse("admin:leads_scanleadphoto_preview", args=[obj.pk])
        return format_html('<a href="{0}" target="_blank"><img src="{0}" style="height:120px"></a>', url)


@admin.register(ScanLead)
class ScanLeadAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "kind",
        "topic",
        "company_name",
        "first_name",
        "last_name",
        "boat_label_display",
        "material",
        "product_label",
        "city",
        "location_source",
        "language",
        "status",
    )
    list_filter = (
        "kind",
        "topic",
        "status",
        "material",
        "product",
        ("photos_ready_at", admin.EmptyFieldListFilter),
        "location_source",
        "language",
        "created_at",
    )
    search_fields = (
        "company_name",
        "first_name",
        "last_name",
        "email",
        "phone",
        "city",
        "boat_brand_name",
        "boat_model_name",
    )
    readonly_fields = (
        "public_id",
        "kind",
        "topic",
        "created_at",
        "modified_at",
        "consent_rodo",
        "consent_at",
        "photos_ready_at",
        "source_ip",
        "user_agent",
        "language",
    )
    list_select_related = ("boat_model__brand",)
    inlines = (ScanLeadPhotoInline,)
    actions = ("action_delete_gdpr",)

    def get_urls(self):
        preview = self.admin_site.admin_view(self.photo_preview_view)
        return [
            path("photos/<int:photo_id>/", preview, name="leads_scanleadphoto_preview"),
            *super().get_urls(),
        ]

    def photo_preview_view(self, request, photo_id):
        """Podgląd zdjęcia leada (plik prywatny) — tylko z prawem podglądu leadów."""
        if not self.has_view_permission(request):
            raise PermissionDenied
        photo = get_object_or_404(ScanLeadPhoto, pk=photo_id)
        return serve_private_file(photo.image)

    @admin.display(description="Mapa")
    def map_link(self, obj):
        if not obj.has_location:
            return "—"
        return format_html('<a href="{}" target="_blank" rel="noopener">Pokaż na OpenStreetMap</a>', obj.map_url)

    @admin.display(description="Łódź")
    def boat_label_display(self, obj):
        return obj.boat_label

    def get_actions(self, request):
        actions = super().get_actions(request)
        # Usuwanie wyłącznie przez serwis (pliki + log)
        actions.pop("delete_selected", None)
        return actions

    def delete_model(self, request, obj):
        delete_lead(lead=obj)

    @admin.action(description="Usuń dane na żądanie (RODO)", permissions=["delete"])
    def action_delete_gdpr(self, request, queryset):
        count = 0
        for lead in queryset:
            delete_lead(lead=lead)
            count += 1
        self.message_user(request, f"Usunięto leady: {count}.", messages.SUCCESS)


@admin.register(DeletedLead)
class DeletedLeadAdmin(admin.ModelAdmin):
    """Tylko podgląd — ślad usunięć (bez danych osobowych)."""

    list_display = ("public_id", "reason", "deleted_at")
    list_filter = ("reason", "deleted_at")
    search_fields = ("public_id",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
