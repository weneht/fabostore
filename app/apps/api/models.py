from rest_framework_api_key.models import AbstractAPIKey


class BuildAPIKey(AbstractAPIKey):
    """Klucz buildu vendeck.com: tylko odczyt katalogu z ``/api/build/v1/``.

    Osobny model, żeby klucz fabo (``APIKey``: katalog + leady) nie otwierał API buildu i odwrotnie.
    """

    class Meta(AbstractAPIKey.Meta):
        verbose_name = "klucz API buildu strony"
        verbose_name_plural = "klucze API buildu strony"
