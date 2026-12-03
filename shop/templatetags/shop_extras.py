from decimal import Decimal, InvalidOperation
from urllib.parse import quote

from django import template
from django.conf import settings

register = template.Library()


@register.filter
def naira(value):
    """Format a number as naira, e.g. 15000 -> ₦15,000."""
    if value in (None, ""):
        return ""
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return value
    if amount == amount.to_integral_value():
        return f"₦{amount:,.0f}"
    return f"₦{amount:,.2f}"


@register.simple_tag
def whatsapp_url(message=""):
    number = settings.STORE.get("whatsapp", "")
    url = f"https://wa.me/{number}"
    if message:
        url += "?text=" + quote(str(message))
    return url
