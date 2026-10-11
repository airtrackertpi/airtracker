from django.contrib import admin

from apps.exports.models import Export


@admin.register(Export)
class ExportAdmin(admin.ModelAdmin):
    list_display = ("id", "run", "format", "file_path", "size_bytes", "created_at")
    list_filter = ("format",)
