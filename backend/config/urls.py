from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Air Tracker — administración"
admin.site.site_title = "Air Tracker"
admin.site.index_title = "Datos y auditoría"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("apps.core.urls")),
    path("api/", include("apps.firms.urls")),
    path("api/", include("apps.sisaire.urls")),
    path("api/", include("apps.hysplit.urls")),
    path("api/", include("apps.boundaries.urls")),
    path("api/", include("apps.exports.urls")),
]
