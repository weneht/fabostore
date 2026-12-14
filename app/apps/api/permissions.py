from rest_framework_api_key.permissions import BaseHasAPIKey

from .models import BuildAPIKey


class HasBuildAPIKey(BaseHasAPIKey):
    """Dostęp tylko z kluczem ``BuildAPIKey`` (nagłówek ``Authorization: Api-Key <klucz>``)."""

    model = BuildAPIKey
