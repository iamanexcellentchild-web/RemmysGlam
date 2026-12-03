from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.index, name="index"),
    path("products/", views.product_list, name="product_list"),
    path("products/add/", views.product_create, name="product_create"),
    path("products/bulk/", views.product_bulk, name="product_bulk"),
    path("products/<int:pk>/edit/", views.product_update, name="product_update"),
    path("products/<int:pk>/delete/", views.product_delete, name="product_delete"),
    path("products/<int:pk>/toggle-stock/", views.product_toggle_stock, name="product_toggle_stock"),
    path("products/<int:pk>/remove-photo/", views.product_remove_photo, name="product_remove_photo"),
    path("categories/", views.category_list, name="category_list"),
    path("categories/add/", views.category_form, name="category_create"),
    path("categories/<int:pk>/edit/", views.category_form, name="category_update"),
    path("categories/<int:pk>/delete/", views.category_delete, name="category_delete"),
    path("orders/", views.order_list, name="order_list"),
    path("orders/<int:pk>/", views.order_detail, name="order_detail"),
    path("orders/<int:pk>/delete/", views.order_delete, name="order_delete"),
    path("customers/", views.user_list, name="user_list"),
    path("customers/<int:pk>/", views.user_detail, name="user_detail"),
    path("customers/<int:pk>/delete/", views.user_delete, name="user_delete"),
]
