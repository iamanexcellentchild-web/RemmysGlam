import logging
import secrets
import string

from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

NIGERIAN_STATES = [
    (s.lower().replace(" ", "-"), s)
    for s in [
        "Abia", "Adamawa", "Akwa Ibom", "Anambra", "Bauchi", "Bayelsa", "Benue", "Borno",
        "Cross River", "Delta", "Ebonyi", "Edo", "Ekiti", "Enugu", "FCT Abuja", "Gombe",
        "Imo", "Jigawa", "Kaduna", "Kano", "Katsina", "Kebbi", "Kogi", "Kwara", "Lagos",
        "Nasarawa", "Niger", "Ogun", "Ondo", "Osun", "Oyo", "Plateau", "Rivers", "Sokoto",
        "Taraba", "Yobe", "Zamfara",
    ]
]


logger = logging.getLogger(__name__)


def delete_image_file_if_unused(storage, name):
    """Remove a replaced/removed product photo from storage (disk or Cloudinary).

    Runs only after the database change is committed, so a failed save never loses
    a photo, and skips files another product still points at.
    """
    def _delete():
        if Product.objects.filter(image=name).exists():
            return
        try:
            storage.delete(name)
        except Exception:  # a missing file or storage hiccup must never break saving a product
            logger.warning("Could not delete old product photo %s", name, exc_info=True)

    transaction.on_commit(_delete)


def unique_slug(instance, value, max_length=170):
    base = slugify(value)[:max_length] or "item"
    slug, n = base, 2
    model = type(instance)
    while model.objects.filter(slug=slug).exclude(pk=instance.pk).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    description = models.TextField(blank=True)
    icon = models.CharField(
        max_length=50, blank=True, default="fa-leaf",
        help_text="Font Awesome icon name, e.g. fa-droplet, fa-jar, fa-spray-can, fa-soap, fa-sun.",
    )
    order = models.PositiveIntegerField(default=0, help_text="Lower numbers show first.")

    class Meta:
        ordering = ["order", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.name, 110)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return f"{reverse('shop:product_list')}?category={self.slug}"


class Product(models.Model):
    SKIN_TYPES = [
        ("all", "All skin types"),
        ("oily", "Oily skin"),
        ("dry", "Dry skin"),
        ("combination", "Combination skin"),
        ("normal", "Normal skin"),
    ]

    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    name = models.CharField(max_length=150, help_text="e.g. Acne Face Serum (skin type is set below).")
    slug = models.SlugField(max_length=180, unique=True, blank=True)
    skin_type = models.CharField(max_length=20, choices=SKIN_TYPES, default="all")
    size = models.CharField(max_length=30, blank=True, help_text="e.g. 30ml, 250g")
    price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="In naira. Leave empty to show “Price on request”.",
    )
    old_price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="Optional. Fill in to show a sale (must be higher than the price).",
    )
    short_description = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    how_to_use = models.TextField(blank=True)
    image = models.ImageField(upload_to="products/", blank=True)
    in_stock = models.BooleanField(default=True)
    is_bestseller = models.BooleanField("Bestseller", default=False)
    is_featured = models.BooleanField("Featured on homepage", default=False)
    is_new = models.BooleanField("New arrival", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category__order", "name", "skin_type"]

    def __str__(self):
        return f"{self.full_name} {self.size}".strip()

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, f"{self.full_name} {self.size}")
        update_fields = kwargs.get("update_fields")
        old_image = None
        if self.pk and (update_fields is None or "image" in update_fields):
            old_image = type(self).objects.filter(pk=self.pk).values_list("image", flat=True).first()
        super().save(*args, **kwargs)
        if old_image and old_image != self.image.name:
            delete_image_file_if_unused(self.image.storage, old_image)

    def get_absolute_url(self):
        return reverse("shop:product_detail", args=[self.slug])

    @property
    def full_name(self):
        if self.skin_type and self.skin_type != "all":
            return f"{self.name} – {self.get_skin_type_display()}"
        return self.name

    @property
    def has_price(self):
        return self.price is not None

    @property
    def can_buy(self):
        return self.has_price and self.in_stock

    @property
    def on_sale(self):
        return self.has_price and self.old_price is not None and self.old_price > self.price

    @property
    def label_tone(self):
        return {"dry": "brown", "oily": "green", "combination": "forest", "normal": "sage"}.get(self.skin_type, "neutral")

    @property
    def enquiry_text(self):
        return f"Hello Remmy's Glam, I'd like to ask about the {self.full_name} {self.size}".strip() + "."


class ProductIngredient(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="ingredients")
    name = models.CharField(max_length=150)
    notes = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self):
        return self.name


class ProductVariant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    name = models.CharField(max_length=80, help_text="e.g. 30ml, 250g")
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    old_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    in_stock = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self):
        return f"{self.product.full_name} — {self.name}"

    @property
    def has_price(self):
        return self.price is not None

    @property
    def can_buy(self):
        return self.has_price and self.in_stock

    @property
    def on_sale(self):
        return self.has_price and self.old_price is not None and self.old_price > self.price


@receiver(post_delete, sender=Product)
def _delete_photo_with_product(sender, instance, **kwargs):
    """Runs for single and bulk deletes alike (dashboard, admin, shell)."""
    if instance.image:
        delete_image_file_if_unused(instance.image.storage, instance.image.name)


def _make_reference():
    alphabet = string.ascii_uppercase + string.digits
    return "RG" + timezone.now().strftime("%y%m%d") + "".join(secrets.choice(alphabet) for _ in range(4))


class Order(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("confirmed", "Confirmed / paid"),
        ("shipped", "Shipped"),
        ("delivered", "Delivered"),
        ("cancelled", "Cancelled"),
    ]

    reference = models.CharField(max_length=20, unique=True, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="orders"
    )
    full_name = models.CharField(max_length=120)
    phone = models.CharField("Phone / WhatsApp number", max_length=30)
    email = models.EmailField(blank=True)
    address = models.TextField("Delivery address")
    city = models.CharField(max_length=80)
    state = models.CharField(max_length=30, choices=NIGERIAN_STATES, default="lagos")
    note = models.TextField("Order note", blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order {self.reference}"

    def save(self, *args, **kwargs):
        if not self.reference:
            ref = _make_reference()
            while Order.objects.filter(reference=ref).exists():
                ref = _make_reference()
            self.reference = ref
        super().save(*args, **kwargs)

    @property
    def item_count(self):
        return sum(i.quantity for i in self.items.all())

    def whatsapp_text(self):
        lines = [f"Hello Remmy's Glam! I just placed order {self.reference} on your website.", ""]
        for item in self.items.all():
            size = f" ({item.size})" if item.size else ""
            lines.append(f"• {item.product_name}{size} x{item.quantity} = ₦{item.line_total:,.0f}")
        lines += [
            "",
            f"Total: ₦{self.total:,.0f}",
            f"Name: {self.full_name}",
            f"Phone: {self.phone}",
            f"Deliver to: {self.address}, {self.city}, {self.get_state_display()}",
        ]
        if self.note:
            lines.append(f"Note: {self.note}")
        return "\n".join(lines)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True, related_name="order_items")
    variant = models.ForeignKey(
        ProductVariant, on_delete=models.SET_NULL, null=True, blank=True, related_name="order_items"
    )
    product_name = models.CharField(max_length=200)
    size = models.CharField(max_length=30, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f"{self.quantity} × {self.product_name}"

    @property
    def line_total(self):
        return self.price * self.quantity
