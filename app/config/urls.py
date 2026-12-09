from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.contrib.auth.decorators import login_not_required
from django.urls import include, path

from apps.pages.views import set_language_view

handler400 = "config.views.handler400"
handler403 = "config.views.handler403"
handler404 = "config.views.handler404"
handler500 = "config.views.handler500"

# Bez prefiksu języka: API, admin, PWA, przełącznik języka
urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/public/v1/", include("apps.api.public_urls")),
    path("api/", include("apps.api.urls")),
    path("i18n/setlang/", set_language_view, name="set_language"),
    path("", include("apps.pages.pwa_urls")),
]

# Strony publiczne: PL bez prefiksu, EN pod /en/
urlpatterns += i18n_patterns(
    path("", include("apps.pages.urls")),
    path("", include("apps.catalog.urls")),
    path("", include("apps.leads.urls")),
    path("", include("apps.users.urls")),
    prefix_default_language=False,
)

if settings.DEBUG:
    from django.urls import re_path
    from django.views.static import serve

    # DEV: media publiczne (grafiki katalogu); na prod serwuje nginx
    urlpatterns += [
        re_path(r"^media/(?P<path>.*)$", login_not_required(serve), {"document_root": settings.MEDIA_ROOT}),
    ]
    if "debug_toolbar" in settings.INSTALLED_APPS:
        urlpatterns += [path("__debug__/", include("debug_toolbar.urls"))]

admin.site.site_header = "administracja"
admin.site.site_title = "fabostore"
admin.site.index_title = ""
