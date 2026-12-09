from django.urls import path
from django.utils.translation import gettext_lazy as _

from . import views

app_name = "users"

urlpatterns = [
    path(_("logowanie/"), views.LoginView.as_view(), name="login"),
    path(_("wyloguj/"), views.LogoutView.as_view(), name="logout"),
    path(_("konto/"), views.AccountView.as_view(), name="account"),
    path(_("konto/reset-hasla/"), views.PasswordResetView.as_view(), name="password_reset"),
    path(_("konto/reset-hasla/wyslano/"), views.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path(
        _("konto/ustaw-haslo/<uidb64>/<token>/"),
        views.PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(_("konto/ustaw-haslo/gotowe/"), views.PasswordResetCompleteView.as_view(), name="password_reset_complete"),
]
