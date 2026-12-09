from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _seed_permission_groups(sender, **kwargs):
    from django.contrib.auth.models import Permission
    from django.db.utils import OperationalError, ProgrammingError

    from apps.users.permission_groups import seed_permission_groups

    try:
        seed_permission_groups()
    except (OperationalError, ProgrammingError, Permission.DoesNotExist):
        return


class UsersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.users"
    verbose_name = "Użytkownicy"

    def ready(self):
        post_migrate.connect(_seed_permission_groups, sender=self)
