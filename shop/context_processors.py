from django.conf import settings

from .models import Category, Order


def store(request):
    cart = request.session.get(settings.CART_SESSION_ID, {}) if hasattr(request, "session") else {}
    try:
        cart_count = sum(int(q) for q in cart.values())
    except (AttributeError, TypeError, ValueError):
        cart_count = 0
    user = getattr(request, "user", None)
    is_staff = bool(user and user.is_authenticated and user.is_staff)
    return {
        "STORE": settings.STORE,
        "cart_count": cart_count,
        "nav_categories": Category.objects.all(),
        # Badge on the staff admin bar / dashboard menu; customers never trigger this query.
        "pending_orders": Order.objects.filter(status="pending").count() if is_staff else 0,
    }
