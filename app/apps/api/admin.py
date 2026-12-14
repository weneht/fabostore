from django.contrib import admin
from rest_framework_api_key.admin import APIKeyModelAdmin

from .models import BuildAPIKey


@admin.register(BuildAPIKey)
class BuildAPIKeyAdmin(APIKeyModelAdmin):
    """Klucz jest pokazywany tylko raz, po utworzeniu; w bazie zostaje jego hash."""
