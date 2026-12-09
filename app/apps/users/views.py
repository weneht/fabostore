from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views import View
from django.views.decorators.debug import sensitive_post_parameters

from .forms import AccountPasswordChangeForm, SecureAuthenticationForm
from .services import (
    change_own_password,
    get_client_ip,
    pre_login_check,
    record_login_failure,
    record_login_success,
)


@method_decorator(login_not_required, name="dispatch")
@method_decorator(sensitive_post_parameters("password"), name="dispatch")
class LoginView(auth_views.LoginView):
    """Logowanie z limitem prób i blokadą konta (wzór z fabo)."""

    template_name = "users/login.html"
    form_class = SecureAuthenticationForm
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        email = request.POST.get("username", "")
        check = pre_login_check(email=email, ip_address=get_client_ip(request))
        form = self.get_form()
        if not check.allowed:
            form.add_error(None, check.message)
            return self.render_to_response(self.get_context_data(form=form), status=400)
        if form.is_valid():
            return self.form_valid(form)
        message = record_login_failure(request=request, email=email)
        if not form.non_field_errors():
            form.add_error(None, message)
        return self.render_to_response(self.get_context_data(form=form), status=400)

    def form_valid(self, form):
        response = super().form_valid(form)
        record_login_success(request=self.request, email=form.cleaned_data.get("username", ""))
        return response


@method_decorator(login_not_required, name="dispatch")
class LogoutView(auth_views.LogoutView):
    """Wylogowanie (POST) dostępne także po wygaśnięciu sesji."""


class AccountView(View):
    """Strona użytkownika: dane konta i zmiana hasła."""

    template_name = "users/account.html"

    def get(self, request):
        return render(request, self.template_name, self._context(AccountPasswordChangeForm(user=request.user)))

    @method_decorator(sensitive_post_parameters())
    def post(self, request):
        form = AccountPasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            change_own_password(user=request.user, new_password=form.cleaned_data["new_password1"], request=request)
            messages.success(request, _("Hasło zostało zmienione."))
            return redirect("users:account")
        return render(request, self.template_name, self._context(form), status=400)

    def _context(self, form):
        return {"password_form": form}


@method_decorator(login_not_required, name="dispatch")
class PasswordResetView(auth_views.PasswordResetView):
    template_name = "users/password_reset.html"
    email_template_name = "users/emails/password_reset_email.txt"
    subject_template_name = "users/emails/password_reset_subject.txt"
    success_url = reverse_lazy("users:password_reset_done")


@method_decorator(login_not_required, name="dispatch")
class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = "users/password_reset_done.html"


@method_decorator(login_not_required, name="dispatch")
class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    """Ustawienie hasła z linku (nowe konto montera lub reset)."""

    template_name = "users/password_reset_confirm.html"
    success_url = reverse_lazy("users:password_reset_complete")

    def form_valid(self, form):
        response = super().form_valid(form)
        user = form.user
        if user.must_change_password:
            user.must_change_password = False
            user.save(update_fields=["must_change_password"])
        return response


@method_decorator(login_not_required, name="dispatch")
class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = "users/password_reset_complete.html"
