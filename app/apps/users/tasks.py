from celery import shared_task


@shared_task
def purge_old_login_attempts_task() -> int:
    """Codziennie (Celery Beat): czyszczenie starych prób logowania."""
    from .services import purge_old_login_attempts

    return purge_old_login_attempts()
