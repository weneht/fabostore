from django.db import models


class TimeStampedModel(models.Model):
    """Dodaje datę utworzenia i modyfikacji (wzór z fabo)."""

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Data utworzenia")
    modified_at = models.DateTimeField(auto_now=True, verbose_name="Data modyfikacji")

    class Meta:
        abstract = True
