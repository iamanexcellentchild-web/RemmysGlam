from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

admin.site.site_header = "Remmy's Glam Admin"
admin.site.site_title = "Remmy's Glam Admin"
admin.site.index_title = "Store administration"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("dashboard/", include("dashboard.urls")),
    path("", include("shop.urls")),
]

# Product photos kept on local disk (your computer, or a server without
# Cloudinary). With Cloudinary configured, photos are served by Cloudinary.
# Django's static() helper only works while DEBUG is on, so serve() is used directly.
if not settings.USE_CLOUDINARY:
    urlpatterns += [
        re_path(rf"^{settings.MEDIA_URL.strip('/')}/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
