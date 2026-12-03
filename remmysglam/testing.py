"""Shared helpers for the test suite (`python manage.py test`)."""
import re
from decimal import Decimal
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

# Tests talk plain http and don't run collectstatic, so switch off the HTTPS
# redirect and use Django's simple static storage (WhiteNoise's manifest
# storage needs collectstatic to have run first).
test_settings = override_settings(
    SECURE_SSL_REDIRECT=False,
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)


def make_catalogue():
    """A small catalogue: a priced product with an extra option, and a price-on-request product."""
    from shop.models import Category, Product, ProductIngredient, ProductVariant

    category = Category.objects.create(name="Face Serums")
    serum = Product.objects.create(
        category=category, name="Acne Face Serum", skin_type="oily", size="30ml", price=Decimal("15000"),
    )
    ProductIngredient.objects.create(product=serum, name="Niacinamide", order=0)
    big_bottle = ProductVariant.objects.create(product=serum, name="60ml", price=Decimal("25000"))
    sunscreen = Product.objects.create(category=category, name="Natural Sunscreen")  # no price
    return {"category": category, "serum": serum, "big_bottle": big_bottle, "sunscreen": sunscreen}


def png_upload(name="photo.png", color="green"):
    """A real (tiny) PNG, so Django's image validation accepts it."""
    buffer = BytesIO()
    Image.new("RGB", (8, 10), color).save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def reset_path_from(text):
    """Pull the /accounts/reset/<uid>/<token>/ path out of an email or page."""
    match = re.search(r"/accounts/reset/[\w-]+/[\w-]+/", text)
    assert match, "no password reset link found"
    return match.group(0)


CHECKOUT_DATA = {
    "full_name": "Adaeze Okafor",
    "phone": "0803 000 0000",
    "email": "adaeze@example.com",
    "address": "12 Allen Avenue",
    "city": "Ikeja",
    "state": "lagos",
    "note": "",
}
