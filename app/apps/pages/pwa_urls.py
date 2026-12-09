"""PWA i pliki techniczne — bez prefiksu języka (scope service workera = „/”)."""

from django.urls import path

from . import views

urlpatterns = [
    path("manifest.webmanifest", views.manifest, name="pwa-manifest"),
    path("sw.js", views.service_worker, name="pwa-sw"),
    path("offline/", views.offline, name="pwa-offline"),
    path("robots.txt", views.robots_txt, name="robots"),
]
