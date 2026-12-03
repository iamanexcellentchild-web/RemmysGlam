import os
from io import StringIO
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import Client, TestCase
from django.urls import reverse

from remmysglam.testing import CHECKOUT_DATA, make_catalogue, reset_path_from, test_settings
from shop.models import Order, OrderItem

User = get_user_model()
PASSWORD = "a-strong-pass-123"


def logged_in_user_id(client):
    return client.session.get("_auth_user_id")


@test_settings
class LoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("ada", "ada@example.com", PASSWORD)

    def setUp(self):
        cache.clear()  # forget failed-login counters between tests

    def login(self, username, password=PASSWORD):
        return self.client.post(reverse("accounts:login"), {"username": username, "password": password})

    def test_login_with_username(self):
        self.assertRedirects(self.login("ada"), reverse("shop:home"))
        self.assertEqual(logged_in_user_id(self.client), str(self.user.pk))

    def test_login_with_email_in_any_case(self):
        self.assertRedirects(self.login("ADA@Example.com"), reverse("shop:home"))
        self.assertEqual(logged_in_user_id(self.client), str(self.user.pk))

    def test_wrong_password_explains_and_does_not_log_in(self):
        response = self.login("ada", "nope")
        self.assertContains(response, "don’t match")
        self.assertIsNone(logged_in_user_id(self.client))

    def test_returns_to_the_page_that_asked_for_login(self):
        response = self.client.post(
            reverse("accounts:login"), {"username": "ada", "password": PASSWORD, "next": reverse("shop:checkout")}
        )
        self.assertRedirects(response, reverse("shop:checkout"), fetch_redirect_response=False)

    def test_pauses_login_after_repeated_wrong_passwords(self):
        for _ in range(settings.LOGIN_MAX_FAILURES):
            self.login("ada", "wrong")
        response = self.login("ada")  # even the right password is refused while paused
        self.assertContains(response, "Too many wrong passwords")
        self.assertIsNone(logged_in_user_id(self.client))

    def test_successful_login_clears_earlier_failures(self):
        for _ in range(settings.LOGIN_MAX_FAILURES - 1):
            self.login("ada", "wrong")
        self.login("ada")
        self.client.logout()
        for _ in range(settings.LOGIN_MAX_FAILURES - 1):
            self.login("ada", "wrong")
        self.assertRedirects(self.login("ada"), reverse("shop:home"))

    def test_disabled_account_cannot_log_in(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.login("ada")
        self.assertIsNone(logged_in_user_id(self.client))


@test_settings
class LogoutTests(TestCase):
    def test_logging_out_lands_on_the_login_page(self):
        self.client.force_login(User.objects.create_user("ada", "ada@example.com", PASSWORD))
        response = self.client.post(reverse("accounts:logout"), follow=True)
        self.assertRedirects(response, reverse("accounts:login"))
        self.assertContains(response, "logged out")
        self.assertIsNone(logged_in_user_id(self.client))

    def test_staff_also_land_on_the_login_page(self):
        self.client.force_login(User.objects.create_user("boss", "boss@example.com", PASSWORD, is_staff=True))
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("accounts:login"))


@test_settings
class PasswordResetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("ada", "ada@example.com", PASSWORD, first_name="Ada")

    def setUp(self):
        cache.clear()

    def test_forgot_password_email_lets_customer_choose_a_new_one(self):
        response = self.client.post(reverse("accounts:password_reset"), {"email": "ADA@example.com"})
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["ada@example.com"])
        self.assertIn("Remmy's Glam", email.subject)
        self.assertIn("Hello Ada", email.body)

        # The emailed link redirects to a token-free URL, then accepts the new password.
        form_page = self.client.get(reset_path_from(email.body), follow=True)
        self.assertContains(form_page, "Choose a new password")
        response = self.client.post(
            form_page.redirect_chain[-1][0], {"new_password1": "brand-new-pass-456", "new_password2": "brand-new-pass-456"}
        )
        self.assertRedirects(response, reverse("accounts:password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("brand-new-pass-456"))

    def test_unknown_email_gets_the_same_page_and_no_email(self):
        response = self.client.post(reverse("accounts:password_reset"), {"email": "nobody@example.com"})
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(mail.outbox, [])

    def test_used_link_shows_expired_page(self):
        self.client.post(reverse("accounts:password_reset"), {"email": "ada@example.com"})
        path = reset_path_from(mail.outbox[0].body)
        page = self.client.get(path, follow=True)
        self.client.post(page.redirect_chain[-1][0], {"new_password1": "brand-new-pass-456", "new_password2": "brand-new-pass-456"})
        self.assertContains(Client().get(path, follow=True), "This link has expired")

    def test_new_password_lifts_a_login_pause(self):
        for _ in range(settings.LOGIN_MAX_FAILURES):
            self.client.post(reverse("accounts:login"), {"username": "ada", "password": "wrong"})
        self.client.post(reverse("accounts:password_reset"), {"email": "ada@example.com"})
        page = self.client.get(reset_path_from(mail.outbox[0].body), follow=True)
        self.client.post(page.redirect_chain[-1][0], {"new_password1": "brand-new-pass-456", "new_password2": "brand-new-pass-456"})
        response = self.client.post(reverse("accounts:login"), {"username": "ada", "password": "brand-new-pass-456"})
        self.assertRedirects(response, reverse("shop:home"))


class EnsureOwnerTests(TestCase):
    """The deploy step that creates the owner login on Render (no Shell on the free tier)."""

    ENV = {
        "DJANGO_SUPERUSER_USERNAME": "remmy",
        "DJANGO_SUPERUSER_EMAIL": "Owner@Example.com",
        "DJANGO_SUPERUSER_PASSWORD": "a-strong-pass-123",
    }

    def run_command(self, **env):
        with mock.patch.dict(os.environ, env):
            call_command("ensure_owner", stdout=StringIO())

    def test_creates_the_owner_on_first_deploy(self):
        self.run_command(**self.ENV)
        owner = User.objects.get(username="remmy")
        self.assertTrue(owner.is_superuser and owner.is_staff)
        self.assertEqual(owner.email, "owner@example.com")
        self.assertTrue(owner.check_password("a-strong-pass-123"))

    def test_later_deploys_never_overwrite_a_changed_password(self):
        self.run_command(**self.ENV)
        owner = User.objects.get(username="remmy")
        owner.set_password("changed-on-the-website-1")
        owner.save()
        self.run_command(**{**self.ENV, "DJANGO_SUPERUSER_PASSWORD": "something-else-entirely"})
        owner.refresh_from_db()
        self.assertTrue(owner.check_password("changed-on-the-website-1"))

    def test_skips_quietly_when_not_configured(self):
        self.run_command(DJANGO_SUPERUSER_USERNAME="")
        self.assertFalse(User.objects.exists())

    def test_refuses_a_weak_password(self):
        with self.assertRaisesMessage(CommandError, "too weak"):
            self.run_command(**{**self.ENV, "DJANGO_SUPERUSER_PASSWORD": "12345678"})
        self.assertFalse(User.objects.exists())


@test_settings
class PasswordChangeTests(TestCase):
    def test_change_password_keeps_customer_logged_in(self):
        user = User.objects.create_user("ada", "ada@example.com", PASSWORD)
        self.client.force_login(user)
        response = self.client.post(reverse("accounts:password_change"), {
            "old_password": PASSWORD, "new_password1": "brand-new-pass-456", "new_password2": "brand-new-pass-456",
        })
        self.assertRedirects(response, reverse("accounts:profile"))
        user.refresh_from_db()
        self.assertTrue(user.check_password("brand-new-pass-456"))
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 200)

    def test_requires_login(self):
        self.assertEqual(self.client.get(reverse("accounts:password_change")).status_code, 302)


@test_settings
class ProfileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.data = make_catalogue()
        cls.user = User.objects.create_user("ada", "ada@example.com", "a-strong-pass-123", first_name="Ada")

    def test_requires_login(self):
        url = reverse("accounts:profile")
        self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")

    def test_lists_orders_and_their_items(self):
        """Regression: this page crashed with OperationalError (missing OrderItem.variant column)."""
        order = Order.objects.create(user=self.user, total=25000, **CHECKOUT_DATA)
        OrderItem.objects.create(
            order=order, product=self.data["serum"], variant=self.data["big_bottle"],
            product_name="Acne Face Serum – Oily skin", size="60ml", price=25000, quantity=1,
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, order.reference)
        self.assertContains(response, "Acne Face Serum")

    def test_updates_details(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("accounts:profile"), {"first_name": "Adaeze", "last_name": "O", "email": "New@Example.com"}
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        self.user.refresh_from_db()
        self.assertEqual((self.user.first_name, self.user.email), ("Adaeze", "new@example.com"))

    def test_rejects_email_used_by_another_account(self):
        User.objects.create_user("bola", "bola@example.com", "a-strong-pass-123")
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("accounts:profile"), {"first_name": "Ada", "last_name": "", "email": "BOLA@example.com"}
        )
        self.assertContains(response, "Another account already uses this email.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "ada@example.com")


@test_settings
class SignUpTests(TestCase):
    def test_signup_creates_account_and_logs_in(self):
        response = self.client.post(reverse("accounts:signup"), {
            "first_name": "Chi", "last_name": "", "username": "chi", "email": "chi@example.com",
            "password1": "a-strong-pass-123", "password2": "a-strong-pass-123",
        })
        self.assertRedirects(response, reverse("shop:home"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), User.objects.get(username="chi").pk)

    def test_signup_rejects_duplicate_email(self):
        User.objects.create_user("chi", "chi@example.com", "a-strong-pass-123")
        response = self.client.post(reverse("accounts:signup"), {
            "first_name": "Chi", "username": "chi2", "email": "CHI@example.com",
            "password1": "a-strong-pass-123", "password2": "a-strong-pass-123",
        })
        self.assertContains(response, "An account with this email already exists.")
