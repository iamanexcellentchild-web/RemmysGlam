import json
import os
import subprocess
import sys
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.template.loader import render_to_string
from django.test import Client, TestCase
from django.urls import reverse

from remmysglam.testing import CHECKOUT_DATA, make_catalogue, test_settings

from .models import Category, Order, Product

# Imports the real settings in a fresh Python process (settings are read once per process),
# then reports what a deploy would get.
SETTINGS_PROBE = """
import json, django
django.setup()
from django.conf import settings
from django.core.files.storage import storages
from django.core.management import get_commands
db = settings.DATABASES["default"]
print(json.dumps({
    "collectstatic_from": get_commands()["collectstatic"],
    "photo_storage": type(storages["default"]).__name__,
    "static_storage": type(storages["staticfiles"]).__name__,
    "no_server_side_cursors": db.get("DISABLE_SERVER_SIDE_CURSORS", False),
    "sslmode": db.get("OPTIONS", {}).get("sslmode"),
    "allowed_hosts": settings.ALLOWED_HOSTS,
    "ssl_redirect": getattr(settings, "SECURE_SSL_REDIRECT", False),
    "debug": settings.DEBUG,
}))
"""


class DeploySettingsTests(TestCase):
    """What Render will get. These caught a crash in collectstatic before the first deploy."""

    def probe(self, **env):
        full_env = {
            **os.environ, "DJANGO_SETTINGS_MODULE": "remmysglam.settings",
            # Real variables beat the local .env file, so these mimic Render exactly.
            "DJANGO_DEBUG": "0", "DJANGO_HTTPS": "1", **env,
        }
        return subprocess.run(
            [sys.executable, "-c", SETTINGS_PROBE], cwd=settings.BASE_DIR, env=full_env,
            capture_output=True, text=True, timeout=120,
        )

    def test_render_with_neon_and_cloudinary(self):
        result = self.probe(
            DJANGO_SECRET_KEY="test-only-secret",
            RENDER_EXTERNAL_HOSTNAME="remmys-glam.onrender.com",
            CLOUDINARY_URL="cloudinary://123:fake@demo",
            DATABASE_URL="postgresql://u:p@ep-quiet-1-pooler.eu-central-1.aws.neon.tech/shop?sslmode=require",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        got = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(got["collectstatic_from"], "django.contrib.staticfiles")  # not cloudinary_storage's broken one
        self.assertEqual(got["photo_storage"], "MediaCloudinaryStorage")
        self.assertEqual(got["static_storage"], "CompressedManifestStaticFilesStorage")
        self.assertTrue(got["no_server_side_cursors"])  # Neon's pooled connection string
        self.assertEqual(got["sslmode"], "require")
        self.assertIn("remmys-glam.onrender.com", got["allowed_hosts"])
        self.assertTrue(got["ssl_redirect"])
        self.assertFalse(got["debug"])

    def test_refuses_to_start_without_a_secret_key(self):
        result = self.probe(DJANGO_SECRET_KEY="")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY is not set", result.stderr)

    def test_bad_cloudinary_url_stops_the_deploy_at_the_first_step(self):
        """The first Render deploy failed on the first photo upload with 'Must supply api_key'."""
        result = self.probe(DJANGO_SECRET_KEY="test-only-secret", CLOUDINARY_URL="cloudinary://:Top-Secret_1@mycloud")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CLOUDINARY_URL is missing the API key", result.stderr)
        self.assertNotIn("Top-Secret_1", result.stderr)  # logs are visible to anyone on the Render team


class CloudinaryUrlCheckTests(TestCase):
    def test_spots_each_common_pasting_mistake(self):
        from remmysglam.settings import cloudinary_url_problem

        self.assertIsNone(cloudinary_url_problem("cloudinary://123456:AbC-secret_9@mycloud"))
        for value, expected in [
            ("cloudinary://:AbC-secret@mycloud", "missing the API key"),
            ("cloudinary://mycloud", "missing the API key"),
            ("cloudinary://123456@mycloud", "missing the API secret"),
            ("cloudinary://123456:AbC-secret@", "missing the cloud name"),
            ("CLOUDINARY_URL=cloudinary://123456:AbC-secret@mycloud", "must start with cloudinary://"),
            ('"cloudinary://123456:AbC-secret@mycloud"', "must start with cloudinary://"),
            ("cloudinary://<your_api_key>:<your_api_secret>@mycloud", "placeholders"),
            ("cloudinary://123456:AbC-secret@mycloud ", "space or line break"),
        ]:
            with self.subTest(value=value):
                self.assertIn(expected, cloudinary_url_problem(value))


@test_settings
class SeedStoreTests(TestCase):
    def test_if_empty_loads_the_starter_catalogue_into_a_new_shop(self):
        call_command("seed_store", "--if-empty", stdout=StringIO())
        self.assertGreaterEqual(Product.objects.count(), 40)
        self.assertTrue(Product.objects.exclude(image="").exists())

    def test_if_empty_never_brings_back_products_the_owner_deleted(self):
        call_command("seed_store", "--if-empty", stdout=StringIO())
        Product.objects.filter(category__name="Toners").delete()
        remaining = Product.objects.count()
        call_command("seed_store", "--if-empty", stdout=StringIO())  # the next deploy
        self.assertEqual(Product.objects.count(), remaining)

    def test_if_empty_leaves_an_owner_built_catalogue_alone(self):
        Category.objects.create(name="My own range")
        call_command("seed_store", "--if-empty", stdout=StringIO())
        self.assertFalse(Product.objects.exists())


class MigrationTests(TestCase):
    def test_models_and_migrations_are_in_sync(self):
        """A model change without `makemigrations` is what crashed /accounts/profile/."""
        out = StringIO()
        try:
            call_command("makemigrations", check=True, dry_run=True, stdout=out, stderr=StringIO())
        except SystemExit:
            self.fail("Models changed without a migration. Run `python manage.py makemigrations`.\n" + out.getvalue())


@test_settings
class StorefrontTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.data = make_catalogue()

    def test_public_pages_render(self):
        serum = self.data["serum"]
        for url in [
            reverse("shop:landing"),
            reverse("shop:home"),
            reverse("shop:product_list"),
            reverse("shop:product_list") + "?skin=oily&sort=price_asc&q=serum",
            serum.get_absolute_url(),
            self.data["sunscreen"].get_absolute_url(),
            reverse("shop:cart_detail"),
            reverse("shop:about"),
            reverse("shop:contact"),
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_product_page_lists_ingredients_and_options(self):
        response = self.client.get(self.data["serum"].get_absolute_url())
        self.assertContains(response, "Niacinamide")
        self.assertContains(response, "60ml")

    def test_price_on_request_product_cannot_be_added_to_bag(self):
        self.client.post(reverse("shop:cart_add", args=[self.data["sunscreen"].pk]))
        self.assertEqual(self.client.session.get("cart", {}), {})

    def test_checkout_saves_order_with_chosen_option_and_database_price(self):
        serum, big_bottle = self.data["serum"], self.data["big_bottle"]
        self.client.post(reverse("shop:cart_add", args=[serum.pk]), {"variant_id": big_bottle.pk, "quantity": 2})

        response = self.client.post(reverse("shop:checkout"), CHECKOUT_DATA)

        order = Order.objects.get()
        self.assertRedirects(response, reverse("shop:order_success", args=[order.reference]))
        self.assertEqual(order.total, Decimal("50000"))
        item = order.items.get()
        self.assertEqual((item.variant, item.size, item.price, item.quantity), (big_bottle, "60ml", Decimal("25000"), 2))
        self.assertEqual(self.client.session["cart"], {})
        self.assertContains(self.client.get(response.url), order.reference)

    def test_order_page_is_hidden_from_other_visitors(self):
        self.client.post(reverse("shop:cart_add", args=[self.data["serum"].pk]))
        self.client.post(reverse("shop:checkout"), CHECKOUT_DATA)
        order = Order.objects.get()
        self.assertEqual(Client().get(reverse("shop:order_success", args=[order.reference])).status_code, 404)


@test_settings
class LandingPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.data = make_catalogue()
        serums = cls.data["category"]
        cls.backup_serum = Product.objects.create(category=serums, name="Face Serum", skin_type="oily", price=9000)
        cls.toner = Product.objects.create(
            category=Category.objects.create(name="Toners", order=2), name="Face Toner", skin_type="oily", price=7000,
        )
        Product.objects.filter(pk=cls.data["serum"].pk).update(is_bestseller=True)

    def test_front_page_is_the_landing_page_and_the_shop_is_one_click_in(self):
        response = self.client.get("/")
        self.assertTemplateUsed(response, "shop/landing.html")
        self.assertContains(response, "data-landing-video")
        self.assertContains(response, "video/landing-360.mp4")
        self.assertContains(response, f'href="{reverse("shop:home")}"')
        self.assertTemplateUsed(self.client.get(reverse("shop:home")), "shop/home.html")

    def test_what_to_get_suggests_one_product_per_category_for_each_skin_type(self):
        response = self.client.get(reverse("shop:landing"))
        oily = next(r for r in response.context["routines"] if r["key"] == "oily")
        self.assertEqual(oily["products"], [self.data["serum"], self.toner])  # bestseller wins its category
        self.assertContains(response, f'{reverse("shop:product_list")}?skin=oily')
        self.assertContains(response, "What should you get?")


@test_settings
class ErrorPageTests(TestCase):
    """With DEBUG off, visitors must see branded pages, never a traceback."""

    def test_500_page_renders_without_request_or_database(self):
        html = render_to_string("500.html")  # exactly how Django renders it: no request, no context
        self.assertIn("something went wrong on our side", html)
        self.assertIn("https://wa.me/", html)

    def test_crash_shows_friendly_500_and_logs_the_traceback(self):
        client = Client(raise_request_exception=False)
        with mock.patch("shop.views.render", side_effect=RuntimeError("boom")), \
                self.assertLogs("django.request", "ERROR") as logs:
            response = client.get(reverse("shop:home"))
        self.assertEqual(response.status_code, 500)
        self.assertContains(response, "something went wrong on our side", status_code=500)
        self.assertNotContains(response, "Traceback", status_code=500)
        self.assertIn("RuntimeError: boom", "\n".join(logs.output))

    def test_unknown_page_shows_store_404(self):
        response = self.client.get("/product/no-such-thing/")
        self.assertContains(response, "We couldn’t find that page", status_code=404)

    def test_expired_form_shows_friendly_csrf_page(self):
        response = Client(enforce_csrf_checks=True).post(reverse("accounts:login"), {"username": "a", "password": "b"})
        self.assertContains(response, "This page has expired", status_code=403)
