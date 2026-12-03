from django.urls import path

from . import views

app_name = "shop"

urlpatterns = [
    path("", views.landing, name="landing"),  # full-screen front page
    path("home/", views.home, name="home"),   # the shop's own home page
    path("shop/", views.product_list, name="product_list"),
    path("product/<slug:slug>/", views.product_detail, name="product_detail"),
    path("bag/", views.cart_detail, name="cart_detail"),
    path("bag/add/<int:product_id>/", views.cart_add, name="cart_add"),
    path("bag/update/<str:item_key>/", views.cart_update, name="cart_update"),
    path("bag/remove/<str:item_key>/", views.cart_remove, name="cart_remove"),
    path("checkout/", views.checkout, name="checkout"),
    path("order/<str:reference>/", views.order_success, name="order_success"),
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),
]
