from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.utils.translation import gettext_lazy as _

from .services import generic_login_error, locked_account_error


class SecureAuthenticationForm(AuthenticationForm):
    """Logowanie e-mailem z obsługą blokady konta."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "inactive": _("To konto jest nieaktywne."),
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.error_messages["invalid_login"] = generic_login_error()
        self.fields["username"].label = _("E-mail")
        self.fields["username"].widget.attrs.update({"autocomplete": "email", "inputmode": "email"})

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if getattr(user, "is_locked", False):
            raise forms.ValidationError(locked_account_error(), code="locked")


class AccountPasswordChangeForm(PasswordChangeForm):
    """Zmiana własnego hasła na stronie konta; zapis przez serwis ``change_own_password``."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].widget.attrs.pop("autofocus", None)
