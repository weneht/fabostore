from django.urls import path

from . import public_lead_views as lead_views

app_name = "public_api"

urlpatterns = [
    path("leads/config/", lead_views.PublicLeadConfigView.as_view(), name="lead-config"),
    path("leads/", lead_views.PublicLeadCreateView.as_view(), name="leads"),
]
