from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .cart import MAX_QTY, Cart
from .forms import CheckoutForm
from .models import Category, Order, OrderItem, Product, ProductVariant

SKIN_TYPE_CARDS = [
    {"key": "oily", "title": "Oily skin", "text": "Shine by midday, visible pores, prone to breakouts.", "tone": "green"},
    {"key": "dry", "title": "Dry skin", "text": "Feels tight after washing, flaky or dull patches.", "tone": "brown"},
    {"key": "combination", "title": "Combination skin", "text": "Oily T-zone with normal-to-dry cheeks.", "tone": "forest"},
    {"key": "normal", "title": "Normal skin", "text": "Balanced, comfortable, rarely oily or tight.", "tone": "sage"},
]

SORT_OPTIONS = {
    "featured": ("Featured", ["-is_bestseller", "-is_featured", "category__order", "name"]),
    "newest": ("Newest", ["-created_at"]),
    "price_asc": ("Price: low to high", [F("price").asc(nulls_last=True), "name"]),
    "price_desc": ("Price: high to low", [F("price").desc(nulls_last=True), "name"]),
    "name": ("Name A–Z", ["name", "skin_type"]),
}


def _safe_next(request, fallback):
    nxt = request.POST.get("next") or request.GET.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return nxt
    return fallback


def _qty(value, default=1):
    try:
        return max(0, min(int(value), MAX_QTY))
    except (TypeError, ValueError):
        return default


def _categories_with_products():
    # Meta.ordering is dropped from GROUP BY queries, so order explicitly.
    return (
        Category.objects.annotate(product_count=Count("products"))
        .filter(product_count__gt=0)
        .order_by("order", "name")
    )


def landing(request):
    """Front page: a full-screen video, then "What should you get?" for each skin type.

    Each skin type gets one pick per category (serum, moisturizer, toner, face wash...),
    preferring in-stock bestsellers, so the owner's catalogue changes show up here by themselves.
    """
    keys = [card["key"] for card in SKIN_TYPE_CARDS]
    products = (
        Product.objects.filter(skin_type__in=keys).select_related("category")
        .order_by("category__order", "category__name", "-in_stock", "-is_bestseller", "-is_featured", "name")
    )
    picks = {key: [] for key in keys}
    seen = set()
    for product in products:
        if (product.skin_type, product.category_id) not in seen and len(picks[product.skin_type]) < 4:
            seen.add((product.skin_type, product.category_id))
            picks[product.skin_type].append(product)
    routines = [{**card, "products": picks[card["key"]]} for card in SKIN_TYPE_CARDS]
    return render(request, "shop/landing.html", {"routines": routines})


def home(request):
    products = Product.objects.select_related("category")
    new_arrivals = list(products.filter(is_new=True)[:4]) or list(products.order_by("-created_at")[:4])
    context = {
        "hero_products": products.filter(is_featured=True).exclude(image="")[:3],
        "bestsellers": products.filter(is_bestseller=True)[:8],
        "new_arrivals": new_arrivals,
        "categories": _categories_with_products(),
        "body_feature": products.filter(category__slug__in=["soaps", "body-scrubs"]).exclude(image="").first(),
        "skin_types": SKIN_TYPE_CARDS,
    }
    return render(request, "shop/home.html", context)


def product_list(request):
    qs = Product.objects.select_related("category")
    q = request.GET.get("q", "").strip()
    category_slug = request.GET.get("category", "").strip()
    skin = request.GET.get("skin", "").strip()
    sort = request.GET.get("sort", "featured")
    active_category = None

    if q:
        qs = qs.filter(
            Q(name__icontains=q) | Q(short_description__icontains=q) | Q(description__icontains=q)
            | Q(category__name__icontains=q) | Q(skin_type__icontains=q)
        )
    if category_slug:
        active_category = Category.objects.filter(slug=category_slug).first()
        if active_category:
            qs = qs.filter(category=active_category)
    if skin in dict(Product.SKIN_TYPES) and skin != "all":
        qs = qs.filter(skin_type__in=[skin, "all"])
    else:
        skin = ""
    if sort not in SORT_OPTIONS:
        sort = "featured"
    qs = qs.order_by(*SORT_OPTIONS[sort][1])

    page_obj = Paginator(qs, 12).get_page(request.GET.get("page"))
    context = {
        "page_obj": page_obj,
        "products": page_obj.object_list,
        "categories": _categories_with_products(),
        "skin_types": [s for s in Product.SKIN_TYPES if s[0] != "all"],
        "sort_options": [(k, v[0]) for k, v in SORT_OPTIONS.items()],
        "q": q,
        "skin": skin,
        "sort": sort,
        "active_category": active_category,
        "active_skin_label": dict(Product.SKIN_TYPES).get(skin, ""),
    }
    return render(request, "shop/product_list.html", context)


def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.select_related("category").prefetch_related("variants", "ingredients"), slug=slug
    )
    purchase_variants = list(product.variants.all())
    available = [variant for variant in purchase_variants if variant.can_buy]
    option_prices = ([product.price] if product.can_buy else []) + [variant.price for variant in available]
    variants = Product.objects.filter(category=product.category, name=product.name).exclude(pk=product.pk)
    related = (
        Product.objects.filter(category=product.category).exclude(pk=product.pk).exclude(name=product.name)[:4]
        or Product.objects.exclude(pk=product.pk).filter(is_bestseller=True)[:4]
    )
    default_variant_id = "" if product.can_buy or not available else available[0].pk
    return render(request, "shop/product_detail.html", {
        "product": product,
        "variants": variants,
        "related": related,
        "purchase_variants": purchase_variants,
        "has_buyable_option": product.can_buy or bool(available),
        "default_variant_id": default_variant_id,
        "starting_price": min(option_prices) if option_prices else None,
    })


def cart_detail(request):
    cart = Cart(request)
    items = list(cart)
    total = sum((i["total"] for i in items), 0)
    return render(request, "shop/cart.html", {"items": items, "total": total})


@require_POST
def cart_add(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    variant_id = request.POST.get("variant_id", "").strip()
    variant = None
    if variant_id:
        if not variant_id.isdigit():
            raise Http404
        variant = get_object_or_404(ProductVariant, pk=variant_id, product=product)
    can_buy = variant.can_buy if variant else product.can_buy
    if not can_buy:
        messages.error(request, "This product can’t be added to your bag yet — message us on WhatsApp to order it.")
        return redirect(product.get_absolute_url())
    qty = _qty(request.POST.get("quantity"), 1) or 1
    Cart(request).add(product, qty, variant=variant)
    option = f" ({variant.name})" if variant else ""
    messages.success(request, f"{product.full_name}{option} added to your bag.")
    return redirect(_safe_next(request, "shop:cart_detail"))


@require_POST
def cart_update(request, item_key):
    cart = Cart(request)
    quantity = _qty(request.POST.get("quantity"), 1)
    product, variant = cart.get_selection(item_key)
    if quantity == 0:
        cart.remove(item_key)
        return redirect("shop:cart_detail")
    if not product or not (variant.can_buy if variant else product.can_buy):
        cart.remove(item_key)
        messages.info(request, "This option is no longer available and was removed from your bag.")
        return redirect("shop:cart_detail")
    cart.add(product, quantity, override=True, variant=variant)
    return redirect("shop:cart_detail")


@require_POST
def cart_remove(request, item_key):
    Cart(request).remove(item_key)
    messages.info(request, "Item removed from your bag.")
    return redirect("shop:cart_detail")


def checkout(request):
    cart = Cart(request)
    items = list(cart)
    if not items:
        messages.info(request, "Your bag is empty. Add a few products first.")
        return redirect("shop:product_list")
    total = sum((i["total"] for i in items), 0)

    if request.method == "POST":
        form = CheckoutForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                order = form.save(commit=False)
                if request.user.is_authenticated:
                    order.user = request.user
                order.total = total
                order.save()
                OrderItem.objects.bulk_create([
                    OrderItem(
                        order=order, product=i["product"], variant=i["variant"],
                        product_name=i["product"].full_name, size=i["size"],
                        price=i["price"], quantity=i["quantity"],
                    )
                    for i in items
                ])
            cart.clear()
            request.session["last_order"] = order.reference
            return redirect("shop:order_success", reference=order.reference)
    else:
        initial = {}
        if request.user.is_authenticated:
            initial = {"full_name": request.user.get_full_name(), "email": request.user.email}
            last = request.user.orders.first()
            if last:
                initial.update(phone=last.phone, address=last.address, city=last.city, state=last.state)
        form = CheckoutForm(initial=initial)
    return render(request, "shop/checkout.html", {"form": form, "items": items, "total": total})


def order_success(request, reference):
    order = get_object_or_404(Order.objects.prefetch_related("items"), reference=reference)
    user = request.user
    allowed = request.session.get("last_order") == reference or (
        user.is_authenticated and (order.user_id == user.id or user.is_staff)
    )
    if not allowed:
        raise Http404
    return render(request, "shop/order_success.html", {"order": order})


def about(request):
    return render(request, "shop/about.html", {"skin_types": SKIN_TYPE_CARDS})


def contact(request):
    return render(request, "shop/contact.html")
