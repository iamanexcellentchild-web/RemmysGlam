from django.contrib import admin
from django.db.models import Count

from .models import Category, Order, OrderItem, Product, ProductIngredient, ProductVariant


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "order", "product_count")
    list_editable = ("order",)
    prepopulated_fields = {"slug": ("name",)}

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_product_count=Count("products"))

    @admin.display(description="Products", ordering="_product_count")
    def product_count(self, obj):
        return obj._product_count


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 0
    fields = ("name", "price", "old_price", "in_stock", "order")


class ProductIngredientInline(admin.TabularInline):
    model = ProductIngredient
    extra = 0
    fields = ("name", "notes", "order")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "skin_type", "size", "category", "price", "in_stock", "is_bestseller")
    list_editable = ("price", "in_stock", "is_bestseller")
    list_filter = ("category", "skin_type", "in_stock", "is_bestseller", "is_featured")
    list_select_related = ("category",)
    search_fields = ("name", "description")
    readonly_fields = ("created_at", "updated_at")
    inlines = [ProductVariantInline, ProductIngredientInline]


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    fields = readonly_fields = ("product", "variant", "product_name", "size", "price", "quantity")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False  # order lines are a record of what was bought


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("reference", "full_name", "phone", "total", "status", "created_at")
    list_filter = ("status", "state", "created_at")
    search_fields = ("reference", "full_name", "phone", "email")
    readonly_fields = ("reference", "total", "created_at", "updated_at")
    inlines = [OrderItemInline]
