from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("app.urls")),
]

handler403 = "app.views.error_403"
handler404 = "app.views.error_404"
