from functools import wraps
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, ProtectedError, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_encode
from django.views.decorators.http import require_POST

from shop.models import Category, Order, Product

from .forms import (
    MAX_PHOTO_MB,
    CategoryForm,
    OrderStatusForm,
    ProductForm,
    ProductIngredientFormSet,
    ProductVariantFormSet,
)

User = get_user_model()


def staff_required(view_func):
    """Only staff accounts (the business owner and team) can use the dashboard."""
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)
    return wrapper


def _safe_next(request, fallback):
    nxt = request.POST.get("next") or request.GET.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return nxt
    return fallback


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _whatsapp_digits(phone):
    """'0803 000 0000' -> '2348030000000' (wa.me needs international digits only)."""
    digits = "".join(c for c in phone or "" if c.isdigit())
    return "234" + digits[1:] if digits.startswith("0") else digits


@staff_required
def index(request):
    orders = Order.objects.all()
    stats = {
        "products": Product.objects.count(),
        "out_of_stock": Product.objects.filter(in_stock=False).count(),
        "no_price": Product.objects.filter(price__isnull=True).count(),
        "pending": orders.filter(status="pending").count(),
        "revenue": orders.exclude(status__in=["cancelled", "pending"]).aggregate(s=Sum("total"))["s"] or 0,
        "orders": orders.count(),
    }
    return render(request, "dashboard/index.html", {
        "stats": stats,
        "recent_orders": orders[:6],
        "attention": Product.objects.filter(Q(in_stock=False) | Q(price__isnull=True)).select_related("category")[:8],
    })


# ----------------------------------------------------------------- products
PRODUCT_BULK_ACTIONS = [
    ("in_stock", "Mark in stock"),
    ("sold_out", "Mark sold out"),
    ("delete", "Delete…"),
]


@staff_required
def product_list(request):
    qs = Product.objects.select_related("category")
    q = request.GET.get("q", "").strip()
    category = request.GET.get("category", "")
    stock = request.GET.get("stock", "")
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(size__icontains=q) | Q(skin_type__icontains=q))
    if category:
        qs = qs.filter(category__slug=category)
    if stock == "in":
        qs = qs.filter(in_stock=True)
    elif stock == "out":
        qs = qs.filter(in_stock=False)
    elif stock == "noprice":
        qs = qs.filter(price__isnull=True)
    page_obj = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(request, "dashboard/product_list.html", {
        "page_obj": page_obj, "q": q, "category": category, "stock": stock,
        "categories": Category.objects.all(), "total": qs.count(), "bulk_actions": PRODUCT_BULK_ACTIONS,
    })


@staff_required
@require_POST
def product_bulk(request):
    """Apply one action to the products ticked in the list. Deleting asks for confirmation first."""
    back = _safe_next(request, reverse("dashboard:product_list"))
    ids = [i for i in request.POST.getlist("ids") if i.isdigit()]
    action = request.POST.get("action", "")
    products = Product.objects.filter(pk__in=ids)
    if not ids or action not in dict(PRODUCT_BULK_ACTIONS):
        messages.error(request, "Tick at least one product, then choose an action.")
        return redirect(back)

    if action in ("in_stock", "sold_out"):
        n = products.update(in_stock=action == "in_stock", updated_at=timezone.now())
        messages.success(request, f"{_plural(n, 'product')} marked {'in stock' if action == 'in_stock' else 'sold out'}.")
        return redirect(back)

    if request.POST.get("confirm") != "yes":
        return render(request, "dashboard/confirm_bulk_delete.html", {
            "products": products.select_related("category"), "next": back,
        })
    with transaction.atomic():
        n = products.delete()[1].get("shop.Product", 0)
    messages.success(request, f"{_plural(n, 'product')} deleted.")
    return redirect(back)


def _product_form_view(request, product=None):
    initial = {}
    category_id = request.GET.get("category", "")
    if product is None and category_id.isdigit():  # "Add product to <category>" from the shop page
        initial["category"] = int(category_id)
    form = ProductForm(request.POST or None, request.FILES or None, instance=product, initial=initial)
    ingredient_formset = ProductIngredientFormSet(request.POST or None, instance=product)
    variant_formset = ProductVariantFormSet(request.POST or None, instance=product)
    if request.method == "POST":
        # Validate all three so every error shows at once.
        valid = all([form.is_valid(), ingredient_formset.is_valid(), variant_formset.is_valid()])
        if valid:
            with transaction.atomic():
                saved = form.save()
                ingredient_formset.instance = saved
                ingredient_formset.save()
                variant_formset.instance = saved
                variant_formset.save()
            messages.success(request, f"“{saved.full_name}” was {'updated' if product else 'added'}.")
            if not product and "add_another" in request.POST:
                return redirect("dashboard:product_create")
            return redirect("dashboard:product_list")
    return render(request, "dashboard/product_form.html", {
        "form": form,
        "ingredient_formset": ingredient_formset,
        "variant_formset": variant_formset,
        "product": product,
        "title": "Edit product" if product else "Add product",
        "max_photo_mb": MAX_PHOTO_MB,
    })


@staff_required
def product_create(request):
    return _product_form_view(request)


@staff_required
def product_update(request, pk):
    return _product_form_view(request, get_object_or_404(Product, pk=pk))


@staff_required
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == "POST":
        name = product.full_name
        product.delete()  # its photo is removed from storage automatically
        messages.success(request, f"“{name}” was deleted.")
        return redirect("dashboard:product_list")
    return render(request, "dashboard/confirm_delete.html", {
        "object_name": product.full_name, "kind": "product",
        "detail": "Its photo, ingredients and options are deleted too. Past orders keep their record of it.",
        "cancel_href": reverse("dashboard:product_list"),
    })


@staff_required
@require_POST
def product_remove_photo(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if product.image:
        product.image = ""  # the old file is deleted from storage once this is saved
        product.save(update_fields=["image", "updated_at"])
        messages.success(request, f"Photo removed from “{product.full_name}”.")
    return redirect(_safe_next(request, reverse("dashboard:product_update", args=[product.pk])))


@staff_required
@require_POST
def product_toggle_stock(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.in_stock = not product.in_stock
    product.save(update_fields=["in_stock", "updated_at"])
    messages.success(request, f"“{product.full_name}” marked {'in stock' if product.in_stock else 'sold out'}.")
    return redirect(_safe_next(request, reverse("dashboard:product_list")))


# --------------------------------------------------------------- categories
@staff_required
def category_list(request):
    # Meta.ordering is dropped from GROUP BY queries, so order explicitly.
    categories = Category.objects.annotate(product_count=Count("products")).order_by("order", "name")
    return render(request, "dashboard/category_list.html", {"categories": categories})


@staff_required
def category_form(request, pk=None):
    category = get_object_or_404(Category, pk=pk) if pk else None
    form = CategoryForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        messages.success(request, f"Category “{obj.name}” saved.")
        return redirect("dashboard:category_list")
    return render(request, "dashboard/category_form.html", {
        "form": form, "category": category, "title": "Edit category" if category else "Add category",
    })


@staff_required
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if request.method == "POST":
        try:
            category.delete()
            messages.success(request, f"Category “{category.name}” deleted.")
        except ProtectedError:
            messages.error(request, "This category still has products. Move or delete them first.")
        return redirect("dashboard:category_list")
    return render(request, "dashboard/confirm_delete.html", {
        "object_name": category.name, "kind": "category",
        "detail": "Categories that still have products can’t be deleted.",
        "cancel_href": reverse("dashboard:category_list"),
    })


# ------------------------------------------------------------------- orders
@staff_required
def order_list(request):
    # Meta.ordering is dropped from GROUP BY queries; without this, pages shuffle.
    qs = Order.objects.annotate(n_items=Sum("items__quantity")).order_by("-created_at", "-pk")
    status = request.GET.get("status", "")
    q = request.GET.get("q", "").strip()
    if status:
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(Q(reference__icontains=q) | Q(full_name__icontains=q) | Q(phone__icontains=q))
    page_obj = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(request, "dashboard/order_list.html", {
        "page_obj": page_obj, "status": status, "q": q, "statuses": Order.STATUS_CHOICES,
    })


@staff_required
def order_detail(request, pk):
    order = get_object_or_404(Order.objects.select_related("user").prefetch_related("items"), pk=pk)
    form = OrderStatusForm(request.POST or None, instance=order)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Order {order.reference} is now “{order.get_status_display()}”.")
        return redirect("dashboard:order_detail", pk=order.pk)
    return render(request, "dashboard/order_detail.html", {
        "order": order, "form": form, "customer_wa": _whatsapp_digits(order.phone),
    })


@staff_required
def order_delete(request, pk):
    order = get_object_or_404(Order, pk=pk)
    if request.method == "POST":
        order.delete()
        messages.success(request, f"Order {order.reference} was deleted.")
        return redirect("dashboard:order_list")
    return render(request, "dashboard/confirm_delete.html", {
        "object_name": f"Order {order.reference}", "kind": "order",
        "detail": "Use this for test or duplicate orders. For real orders, set the status to Cancelled instead "
                  "so your records stay complete.",
        "cancel_href": reverse("dashboard:order_detail", args=[order.pk]),
    })


# ---------------------------------------------------------------- customers
def can_manage(actor, target):
    """Staff manage customer accounts; only superusers manage other staff.

    Nobody can change their own account or a superuser's here (use /django-admin/ for that),
    so the owner can't be locked out by accident.
    """
    if target.pk == actor.pk or target.is_superuser:
        return False
    return actor.is_superuser or not target.is_staff


@staff_required
def user_list(request):
    qs = User.objects.annotate(order_count=Count("orders")).order_by("-date_joined", "-pk")
    q = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    if q:
        qs = qs.filter(
            Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q)
        )
    if role == "customers":
        qs = qs.filter(is_staff=False)
    elif role == "staff":
        qs = qs.filter(is_staff=True)
    elif role == "disabled":
        qs = qs.filter(is_active=False)
    page_obj = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/user_list.html", {
        "page_obj": page_obj, "q": q, "role": role, "total": qs.count(),
    })


@staff_required
def user_detail(request, pk):
    target = get_object_or_404(User, pk=pk)
    allowed = can_manage(request.user, target)
    reset_link = None

    if request.method == "POST":
        action = request.POST.get("action")
        if not allowed or (action == "toggle_staff" and not request.user.is_superuser):
            messages.error(request, "You don’t have permission to change this account.")
            return redirect("dashboard:user_detail", pk=target.pk)
        if action == "toggle_active":
            target.is_active = not target.is_active
            target.save(update_fields=["is_active"])
            messages.success(request, f"{target.get_username()} can {'now' if target.is_active else 'no longer'} log in.")
        elif action == "toggle_staff":
            target.is_staff = not target.is_staff
            target.save(update_fields=["is_staff"])
            messages.success(
                request, f"{target.get_username()} {'now has' if target.is_staff else 'no longer has'} dashboard access."
            )
        elif action == "reset_link":
            uid = urlsafe_base64_encode(force_bytes(target.pk))
            token = default_token_generator.make_token(target)
            reset_link = request.build_absolute_uri(reverse("accounts:password_reset_confirm", args=[uid, token]))
        else:
            messages.error(request, "Unknown action.")
        if reset_link is None:
            return redirect("dashboard:user_detail", pk=target.pk)

    orders = target.orders.annotate(n_items=Sum("items__quantity")).order_by("-created_at", "-pk")
    spent = target.orders.exclude(status="cancelled").aggregate(s=Sum("total"))["s"] or 0
    latest = target.orders.order_by("-created_at").first()
    customer_phone = _whatsapp_digits(latest.phone) if latest else ""
    reset_whatsapp_url = ""
    if reset_link:
        days = settings.PASSWORD_RESET_TIMEOUT // 86400
        text = (
            f"Hello {target.first_name or target.get_username()}, here is your link to choose a new "
            f"{settings.STORE['name']} password. It works once and expires in {days} days:\n{reset_link}"
        )
        reset_whatsapp_url = f"https://wa.me/{customer_phone}?text={quote(text)}"
    return render(request, "dashboard/user_detail.html", {
        "target": target,
        "orders": orders[:25],
        "order_count": target.orders.count(),
        "spent": spent,
        "can_manage": allowed,
        "can_toggle_staff": allowed and request.user.is_superuser,
        "reset_link": reset_link,
        "reset_whatsapp_url": reset_whatsapp_url,
        "customer_phone": customer_phone,
        "reset_days": settings.PASSWORD_RESET_TIMEOUT // 86400,
    })


@staff_required
def user_delete(request, pk):
    target = get_object_or_404(User, pk=pk)
    if not can_manage(request.user, target):
        messages.error(request, "You don’t have permission to delete this account.")
        return redirect("dashboard:user_detail", pk=target.pk)
    if request.method == "POST":
        name = target.get_username()
        target.delete()
        messages.success(request, f"Account “{name}” was deleted. Their past orders are kept as guest orders.")
        return redirect("dashboard:user_list")
    return render(request, "dashboard/confirm_delete.html", {
        "object_name": target.get_username(), "kind": "account",
        "detail": "They won’t be able to log in. Their past orders stay in the Orders list as guest orders. "
                  "To pause an account instead, use “Disable login”.",
        "cancel_href": reverse("dashboard:user_detail", args=[target.pk]),
    })
