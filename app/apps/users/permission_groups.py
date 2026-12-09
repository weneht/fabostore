"""Pakiety uprawnień przypinane do grup.

Kod aplikacji sprawdza wyłącznie ``user.has_perm``. Grupy służą tylko do
przypisywania gotowego zestawu uprawnień w adminie (wzór z fabo).
"""

from __future__ import annotations

from django.contrib.auth.models import Group, Permission

GROUP_INSTALLER = "INSTALLER"

GROUP_PERMISSIONS: dict[str, tuple[tuple[str, str], ...]] = {
    GROUP_INSTALLER: (("users", "access_installer_area"),),
}


def seed_permission_groups(*, group_model=Group, permission_model=Permission) -> None:
    """Tworzy/aktualizuje grupy i ich uprawnienia (idempotentnie)."""
    for group_name, perm_keys in GROUP_PERMISSIONS.items():
        group, _ = group_model.objects.get_or_create(name=group_name)
        permissions = [
            permission_model.objects.get(content_type__app_label=app_label, codename=codename)
            for app_label, codename in perm_keys
        ]
        group.permissions.set(permissions)
