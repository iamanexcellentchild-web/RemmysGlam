from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.messages.views import SuccessMessageMixin
from django.core.cache import cache
from django.shortcuts import redirect, render, resolve_url
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import LoginForm, ProfileForm, SignUpForm


class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    form_class = LoginForm
    redirect_authenticated_user = True

    def get_default_redirect_url(self):
        # Used only when there's no ?next=: staff land in the dashboard, customers in the shop.
        if self.request.user.is_staff:
            return resolve_url("dashboard:index")
        return super().get_default_redirect_url()


class LogoutView(auth_views.LogoutView):
    """Logging out lands on the login page (settings.LOGOUT_REDIRECT_URL) with a short note."""

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.success(request, "You’ve been logged out. See you soon!")
        return response


def signup(request):
    if request.user.is_authenticated:
        return redirect("shop:home")
    nxt = request.POST.get("next") or request.GET.get("next", "")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, f"Welcome to Remmy's Glam, {user.first_name or user.username}!")
        if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            return redirect(nxt)
        return redirect("shop:home")
    return render(request, "accounts/signup.html", {"form": form, "next": nxt})


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your details have been updated.")
        return redirect("accounts:profile")
    orders = request.user.orders.prefetch_related("items")
    return render(request, "accounts/profile.html", {"form": form, "orders": orders})


class PasswordChangeView(SuccessMessageMixin, auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")
    success_message = "Your password has been changed."


class PasswordResetView(auth_views.PasswordResetView):
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/email/password_reset.txt"
    subject_template_name = "accounts/email/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")

    @property
    def extra_email_context(self):  # emails render without the request, so pass store details in
        return {"store": settings.STORE}


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")

    def form_valid(self, form):
        response = super().form_valid(form)
        # A fresh password also lifts any "too many attempts" pause on this account.
        for identifier in (form.user.get_username(), form.user.email):
            if identifier:
                cache.delete(LoginForm._throttle_key(identifier))
        return response
