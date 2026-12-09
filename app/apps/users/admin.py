from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm

from .models import CustomUser, LoginAttempt
from .services import create_installer, send_set_password_email, unlock_account


class InstallerCreationForm(forms.ModelForm):
    """Nowe konto montera — bez hasła; monter ustawia je przez link z e-maila."""

    send_link = forms.BooleanField(label="Wyślij link do ustawienia hasła", required=False, initial=True)

    class Meta:
        model = CustomUser
        fields = ("email", "first_name", "last_name", "phone", "language")

    def save(self, commit=True):
        # Zapis realizuje serwis w save_model (grupa INSTALLER + nieużywalne hasło)
        return super().save(commit=False)


class CustomUserChangeForm(UserChangeForm):
    class Meta:
        model = CustomUser
        fields = "__all__"


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    add_form = InstallerCreationForm
    form = CustomUserChangeForm
    model = CustomUser
    ordering = ("email",)
    list_display = ("email", "first_name", "last_name", "is_active", "is_locked", "is_staff", "last_login")
    list_filter = ("is_active", "is_locked", "is_staff", "groups")
    search_fields = ("email", "first_name", "last_name", "phone")
    actions = ("action_send_set_password", "action_unlock")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Dane", {"fields": ("first_name", "last_name", "phone", "language")}),
        ("Status", {"fields": ("is_active", "is_locked", "locked_at", "must_change_password")}),
        ("Uprawnienia", {"fields": ("is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Daty", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            "Nowe konto montera",
            {
                "classes": ("wide",),
                "fields": ("email", "first_name", "last_name", "phone", "language", "send_link"),
                "description": "Konto trafia do grupy INSTALLER. Hasło monter ustawia sam przez link z e-maila.",
            },
        ),
    )
    readonly_fields = ("locked_at", "last_login", "date_joined")

    def save_model(self, request, obj, form, change):
        if change:
            return super().save_model(request, obj, form, change)
        user = create_installer(
            email=form.cleaned_data["email"],
            first_name=form.cleaned_data.get("first_name", ""),
            last_name=form.cleaned_data.get("last_name", ""),
            phone=form.cleaned_data.get("phone", ""),
            language=form.cleaned_data.get("language", "pl"),
        )
        obj.pk = user.pk
        obj._state.adding = False
        if form.cleaned_data.get("send_link"):
            send_set_password_email(user=user, request=request)
            self.message_user(request, f"Wysłano link do ustawienia hasła na {user.email}.", messages.SUCCESS)

    def save_related(self, request, form, formsets, change):
        if change:
            super().save_related(request, form, formsets, change)

    @admin.action(description="Wyślij link do ustawienia hasła")
    def action_send_set_password(self, request, queryset):
        for user in queryset:
            send_set_password_email(user=user, request=request)
        self.message_user(request, f"Wysłano linki: {queryset.count()}.", messages.SUCCESS)

    @admin.action(description="Odblokuj konto")
    def action_unlock(self, request, queryset):
        for user in queryset:
            unlock_account(user=user)
        self.message_user(request, f"Odblokowano: {queryset.count()}.", messages.SUCCESS)


@admin.register(LoginAttempt)
class LoginAttemptAdmin(admin.ModelAdmin):
    list_display = ("email", "ip_address", "success", "attempted_at")
    list_filter = ("success",)
    search_fields = ("email", "ip_address")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
