"""A simple session-based shopping bag. Prices always come from the database."""
from decimal import Decimal

from django.conf import settings

from .models import Product, ProductVariant

MAX_QTY = 50


class Cart:
    def __init__(self, request):
        self.session = request.session
        cart = self.session.get(settings.CART_SESSION_ID)
        if not isinstance(cart, dict):
            cart = {}
            self.session[settings.CART_SESSION_ID] = cart
        self.cart = cart

    @staticmethod
    def key_for(product, variant=None):
        return f"v-{variant.pk}" if variant else str(product.pk)

    def add(self, product, quantity=1, override=False, variant=None):
        key = self.key_for(product, variant)
        current = 0 if override else int(self.cart.get(key, 0))
        qty = max(0, min(current + int(quantity), MAX_QTY))
        if qty:
            self.cart[key] = qty
        else:
            self.cart.pop(key, None)
        self.save()

    def remove(self, item_key):
        self.cart.pop(str(item_key), None)
        self.save()

    def get_selection(self, item_key):
        item_key = str(item_key)
        if item_key.startswith("v-") and item_key[2:].isdigit():
            variant = ProductVariant.objects.select_related("product").filter(pk=int(item_key[2:])).first()
            return (variant.product, variant) if variant else (None, None)
        if item_key.isdigit():
            product = Product.objects.filter(pk=int(item_key)).first()
            return (product, None) if product else (None, None)
        return None, None

    def clear(self):
        self.session[settings.CART_SESSION_ID] = {}
        self.cart = self.session[settings.CART_SESSION_ID]
        self.save()

    def save(self):
        self.session.modified = True

    def __iter__(self):
        product_ids = [int(key) for key in self.cart if key.isdigit()]
        variant_ids = [
            int(key[2:]) for key in self.cart if key.startswith("v-") and key[2:].isdigit()
        ]
        products = Product.objects.filter(pk__in=product_ids).select_related("category")
        variants = ProductVariant.objects.filter(pk__in=variant_ids).select_related("product", "product__category")
        products_by_id = {product.pk: product for product in products}
        variants_by_id = {variant.pk: variant for variant in variants}

        for key, quantity in self.cart.items():
            try:
                qty = int(quantity)
            except (TypeError, ValueError):
                continue
            if qty <= 0:
                continue
            variant = variants_by_id.get(int(key[2:])) if key.startswith("v-") and key[2:].isdigit() else None
            product = variant.product if variant else products_by_id.get(int(key)) if key.isdigit() else None
            if not product:
                continue
            if variant:
                if not variant.can_buy:
                    continue
                price, size = variant.price, variant.name
            else:
                if not product.can_buy:
                    continue
                price, size = product.price, product.size
            yield {
                "key": key, "product": product, "variant": variant, "size": size,
                "quantity": qty, "price": price, "total": price * qty,
            }

    def __len__(self):
        return sum(int(q) for q in self.cart.values())

    def get_total(self):
        return sum((item["total"] for item in self), Decimal("0"))
