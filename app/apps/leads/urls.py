from django.urls import path
from django.utils.translation import gettext_lazy as _

from . import views

app_name = "leads"

urlpatterns = [
    path(_("skanowanie/"), views.lead_create, name="create"),
    path(_("wycena/"), views.lead_create, {"mode": "quote"}, name="quote"),
    path(_("skanowanie/dziekujemy/"), views.lead_thanks, name="thanks"),
    path("leads/photos/<int:photo_id>/", views.lead_photo, name="photo"),
]
