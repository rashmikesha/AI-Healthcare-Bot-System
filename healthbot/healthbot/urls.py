from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "AI Healthcare Bot - Administration"
admin.site.site_title = "AI Healthcare Bot admin"
admin.site.index_title = "Knowledge base, keyword mappings and evaluation"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("triage.urls")),
]
