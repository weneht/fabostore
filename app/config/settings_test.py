"""Profil ustawień Django dla pytest."""

from config.settings import *  # noqa: F403

SECRET_KEY = "test"
DEBUG = False
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
USE_X_ACCEL_REDIRECT = False
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
STORAGES = {
    **STORAGES,  # noqa: F405
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": []}  # noqa: F405

# Lokalnie (poza Dockerem) baza DEV jest wystawiona na localhost:5434
import os  # noqa: E402

DATABASES["default"]["HOST"] = os.environ.get("SQL_HOST", "localhost")  # noqa: F405
DATABASES["default"]["PORT"] = os.environ.get("SQL_PORT", "5434")  # noqa: F405
