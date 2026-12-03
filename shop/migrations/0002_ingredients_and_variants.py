"""
Ingredients become their own rows (ProductIngredient), products get extra
purchase options (ProductVariant), and order lines remember which option was
bought (OrderItem.variant).

Any text already typed into the old Product.ingredients field is split into
one ProductIngredient per entry before that field is dropped, so nothing is lost.
"""
import re

import django.db.models.deletion
from django.db import migrations, models

NAME_MAX = 150
SPLIT = re.compile(r"[\r\n;]+|,\s+")  # "1,3-propanediol" has no space, so it stays whole


def text_to_rows(apps, schema_editor):
    Product = apps.get_model("shop", "Product")
    ProductIngredient = apps.get_model("shop", "ProductIngredient")
    rows = []
    for product in Product.objects.exclude(ingredients_text="").only("pk", "ingredients_text"):
        parts = [p.strip() for p in SPLIT.split(product.ingredients_text) if p.strip()]
        for position, part in enumerate(parts):
            name = part if len(part) <= NAME_MAX else part[: NAME_MAX - 1] + "…"
            notes = part if name != part else ""
            rows.append(ProductIngredient(product_id=product.pk, name=name, notes=notes, order=position))
    ProductIngredient.objects.bulk_create(rows, batch_size=500)


def rows_to_text(apps, schema_editor):
    Product = apps.get_model("shop", "Product")
    ProductIngredient = apps.get_model("shop", "ProductIngredient")
    names = {}
    for ing in ProductIngredient.objects.order_by("product_id", "order", "pk"):
        names.setdefault(ing.product_id, []).append(ing.notes or ing.name)
    for product_id, items in names.items():
        Product.objects.filter(pk=product_id).update(ingredients_text=", ".join(items))


class Migration(migrations.Migration):

    dependencies = [
        ("shop", "0001_initial"),
    ]

    operations = [
        # Free up the name "ingredients" for the new reverse relation.
        migrations.RenameField(model_name="product", old_name="ingredients", new_name="ingredients_text"),
        migrations.CreateModel(
            name="ProductIngredient",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150)),
                ("notes", models.TextField(blank=True)),
                ("order", models.PositiveIntegerField(default=0)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="ingredients", to="shop.product")),
            ],
            options={
                "ordering": ["order", "pk"],
            },
        ),
        migrations.CreateModel(
            name="ProductVariant",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(help_text="e.g. 30ml, 250g", max_length=80)),
                ("price", models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
                ("old_price", models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
                ("in_stock", models.BooleanField(default=True)),
                ("order", models.PositiveIntegerField(default=0)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="variants", to="shop.product")),
            ],
            options={
                "ordering": ["order", "pk"],
            },
        ),
        migrations.AddField(
            model_name="orderitem",
            name="variant",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="order_items", to="shop.productvariant"),
        ),
        migrations.RunPython(text_to_rows, rows_to_text),
        migrations.RemoveField(model_name="product", name="ingredients_text"),
    ]
