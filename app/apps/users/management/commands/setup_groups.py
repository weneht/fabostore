from django.core.management.base import BaseCommand

from apps.users.permission_groups import GROUP_PERMISSIONS, seed_permission_groups


class Command(BaseCommand):
    help = "Tworzy grupy (INSTALLER) i przypisuje pakiety uprawnień."

    def handle(self, *args, **options):
        seed_permission_groups()
        self.stdout.write(self.style.SUCCESS(f"Grupy skonfigurowane: {', '.join(GROUP_PERMISSIONS)}"))
