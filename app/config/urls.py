from django.conf import settings
from django.contrib import admin
from django.contrib.auth.decorators import login_not_required
from django.urls import include, path

handler400 = "config.views.handler400"
handler403 = "config.views.handler403"
handler404 = "config.views.handler404"
handler500 = "config.views.handler500"

# fabostore to backend: API (fabo, build vendeck.com z kluczem, publiczne leady) i admin. Strony są na vendeck.com.
urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/public/v1/", include("apps.api.public_urls")),
    path("api/build/v1/", include("apps.api.build_urls")),
    path("api/", include("apps.api.urls")),
]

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
