"""Ustawienia fabostore — jeden plik, przełączany przez ENVMODE (DEV|PROD) jak w fabo."""

import os
from pathlib import Path

from celery.schedules import crontab
from django.contrib.messages import constants as messages
from django.utils.translation import gettext_lazy as _

BASE_DIR = Path(__file__).resolve().parent.parent


# -----------------------------------------------------------------------------
# Helpery env
# -----------------------------------------------------------------------------


def _env_str(name: str, default: str | None = None) -> str | None:
    """String z env — obcina whitespace i cudzysłowy; pusty → default."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    cleaned = raw.strip().strip('"').strip("'")
    return cleaned if cleaned else default


def _env_bool(name: str, default: str = "") -> bool:
    """Bool z env — string „False” nie jest truthy."""
    raw = os.environ.get(name, default)
    return (raw or "").strip().strip('"').strip("'").lower() in ("1", "true", "yes")


def _env_int(name: str, default: int) -> int:
    raw = _env_str(name)
    return int(raw) if raw and raw.lstrip("-").isdigit() else default


def _env_list(name: str, default: str = "") -> list[str]:
    """Lista rozdzielona spacjami; obcina cudzysłowy z plików env_file Dockera."""
    raw = (os.environ.get(name, default) or "").strip().strip('"').strip("'")
    return [part.strip().strip('"').strip("'") for part in raw.split() if part.strip()]


# -----------------------------------------------------------------------------
# Podstawy
# -----------------------------------------------------------------------------

DEBUG = _env_bool("DEBUG")
ENVMODE = _env_str("ENVMODE", "PROD")

try:
    VERSION_TAG = (BASE_DIR / ".version").read_text().strip()
except FileNotFoundError:
    VERSION_TAG = "dev"

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

SECRET_KEY = _env_str("SECRET_KEY")

ALLOWED_HOSTS = _env_list("DJANGO_ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = _env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
if ENVMODE == "DEV":
    CSRF_TRUSTED_ORIGINS += ["http://localhost:8200", "http://127.0.0.1:8200"]

# Publiczny adres serwisu (linki w e-mailach, absolutne URL-e poza requestem)
SITE_URL = (_env_str("SITE_URL", "http://localhost:8200") or "").rstrip("/")


# -----------------------------------------------------------------------------
# Bezpieczeństwo i użytkownicy
# -----------------------------------------------------------------------------

AUTH_USER_MODEL = "users.CustomUser"

LOGIN_URL = "users:login"
# Po zalogowaniu: ?next= (strona, z której przyszło logowanie), inaczej strona główna
LOGIN_REDIRECT_URL = "pages:home"
LOGOUT_REDIRECT_URL = "pages:home"

# Limit prób logowania (wzór z fabo)
LOGIN_MAX_ATTEMPTS = 5
LOGIN_ATTEMPT_WINDOW_SECONDS = 15 * 60
# Jak długo trzymamy rejestr prób logowania (IP) — czyści task Celery Beat
LOGIN_ATTEMPT_RETENTION_DAYS = 90

# Monter pracuje na telefonie — długa sesja, bez wylogowania po bezczynności
SESSION_COOKIE_AGE = _env_int("SESSION_COOKIE_AGE", 14 * 24 * 60 * 60)

CSRF_FAILURE_VIEW = "config.views.csrf_failure"

# Do zewnętrznych serwisów idzie tylko domena (bez ścieżki). Wymagane przez OpenStreetMap:
# przy domyślnym „same-origin” przeglądarka nie wysyła Referer i kafelki mapy są blokowane (403).
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

if ENVMODE != "DEV":
    SESSION_COOKIE_NAME = "fabostore_sessionid"
    CSRF_COOKIE_NAME = "fabostore_csrf"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    CSRF_COOKIE_SAMESITE = "Lax"
    # Serwis publiczny za HTTPS (nginx + Let's Encrypt)
    SESSION_COOKIE_SECURE = _env_bool("DJANGO_COOKIE_SECURE", "1")
    CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_CONTENT_TYPE_NOSNIFF = True
    # HSTS: przeglądarka przez rok łączy się tylko po HTTPS. Django wysyła nagłówek
    # wyłącznie w odpowiedziach HTTPS, więc działa dopiero po uruchomieniu certyfikatu.
    # Bez includeSubDomains/preload — domena może mieć inne subdomeny bez HTTPS.
    SECURE_HSTS_SECONDS = _env_int("SECURE_HSTS_SECONDS", 31536000)

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# -----------------------------------------------------------------------------
# Baza danych i cache
# -----------------------------------------------------------------------------

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _env_str("SQL_DATABASE", "fabostore"),
        "USER": _env_str("SQL_USER", "fabostore"),
        "PASSWORD": _env_str("SQL_PASSWORD", "fabostore"),
        "HOST": _env_str("SQL_HOST", "localhost"),
        "PORT": _env_str("SQL_PORT", "5432"),
        "CONN_MAX_AGE": _env_int("SQL_CONN_MAX_AGE", 60),
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": _env_str("REDIS_CACHE_URL", "redis://redis:6379/2"),
    }
}


# -----------------------------------------------------------------------------
# Aplikacje
# -----------------------------------------------------------------------------

INSTALLED_APPS = [
    # modeltranslation musi być przed admin
    "modeltranslation",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    # Zewnętrzne
    "django_celery_beat",
    "django_htmx",
    "corsheaders",
    "widget_tweaks",
    "rest_framework",
    "rest_framework_api_key",
    "drf_spectacular",
    # Wspólne
    "theme",
    "common",
    # Aplikacje projektu
    "apps.users",
    "apps.catalog",
    "apps.leads",
    "apps.api",
    "apps.pages",
    # Musi być ostatnia
    "django_cleanup.apps.CleanupConfig",
]

MIDDLEWARE = [
    "common.middleware.HealthCheckMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "common.middleware.AppVersionHeaderMiddleware",
    # CORS przed CommonMiddleware (odpowiedzi na preflight i nagłówki dla /api/public/)
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "common.middleware.HtmxLoginRedirectMiddleware",
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "apps.users.middleware.ForcePasswordChangeMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

if ENVMODE == "DEV" and DEBUG:
    INSTALLED_APPS += ["debug_toolbar"]
    MIDDLEWARE += ["debug_toolbar.middleware.DebugToolbarMiddleware"]
    DEBUG_TOOLBAR_CONFIG = {"SHOW_TOOLBAR_CALLBACK": lambda request: DEBUG, "SHOW_COLLAPSED": True}

MESSAGE_TAGS = {
    messages.DEBUG: "secondary",
    messages.INFO: "info",
    messages.SUCCESS: "success",
    messages.WARNING: "warning",
    messages.ERROR: "danger",
}


# -----------------------------------------------------------------------------
# Szablony
# -----------------------------------------------------------------------------

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "theme" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "common.context_processors.global_variables",
                "apps.leads.context_processors.scan",
            ],
        },
    },
]


# -----------------------------------------------------------------------------
# Statyki i media
# -----------------------------------------------------------------------------

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = []

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "mediafiles"
# Pliki prywatne (zdjęcia leadów) — poza /media/, serwowane tylko przez API / admina
PRIVATE_MEDIA_ROOT = BASE_DIR / "privatefiles"
# W PROD nginx oddaje plik prywatny przez X-Accel-Redirect; w DEV Django zwraca FileResponse.
USE_X_ACCEL_REDIRECT = ENVMODE != "DEV"
PRIVATE_MEDIA_INTERNAL_PREFIX = "/internal-private/"

# local (domyślnie) | s3 — decyzja o hostingu mediów zapada później
MEDIA_STORAGE = (_env_str("MEDIA_STORAGE", "local") or "local").lower()

if MEDIA_STORAGE == "s3":
    _s3_options = {
        "bucket_name": _env_str("S3_BUCKET_NAME"),
        "endpoint_url": _env_str("S3_ENDPOINT_URL"),
        "region_name": _env_str("S3_REGION_NAME"),
        "access_key": _env_str("S3_ACCESS_KEY_ID"),
        "secret_key": _env_str("S3_SECRET_ACCESS_KEY"),
        "file_overwrite": False,
    }
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {**_s3_options, "location": "public", "querystring_auth": False, "default_acl": "public-read"},
        },
        "private": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                **_s3_options,
                "location": "private",
                "querystring_auth": True,
                "default_acl": "private",
                "querystring_expire": 600,
            },
        },
    }
else:
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "private": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": PRIVATE_MEDIA_ROOT, "base_url": None},
        },
    }

STORAGES["staticfiles"] = {"BACKEND": "django.contrib.staticfiles.storage.ManifestStaticFilesStorage"}

# Limity uploadu (formularz leada, API)
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
UPLOAD_MAX_IMAGE_BYTES = 15 * 1024 * 1024
# Maks. liczba plików w jednym żądaniu (formularz leada: LEAD_MAX_PHOTOS + zapas na błąd walidacji zamiast 400 Django)
DATA_UPLOAD_MAX_NUMBER_FILES = 20
LEAD_MAX_PHOTOS = 10
# Dłuższy bok zdjęcia po przetworzeniu (px)
IMAGE_MAX_SIDE = 2560


# -----------------------------------------------------------------------------
# Język i czas
# -----------------------------------------------------------------------------

LANGUAGE_CODE = "pl"
LANGUAGES = [
    ("pl", _("Polski")),
    ("en", _("English")),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Europe/Warsaw"
USE_I18N = True
USE_TZ = True

# Brak tłumaczenia EN → pokazujemy PL
MODELTRANSLATION_DEFAULT_LANGUAGE = "pl"
MODELTRANSLATION_FALLBACK_LANGUAGES = ("pl",)


# -----------------------------------------------------------------------------
# REST API (fabo → fabostore)
# -----------------------------------------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework_api_key.permissions.HasAPIKey"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "anon": _env_str("API_THROTTLE_RATE", "600/min"),
        # Publiczne API dla vendeck.com (limit z IP)
        "public": _env_str("PUBLIC_API_THROTTLE_RATE", "120/min"),
    },
    # Jedno proxy (nginx): IP klienta = ostatni wpis X-Forwarded-For (wcześniejsze można podrobić)
    "NUM_PROXIES": 1,
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 50,
    "UNAUTHENTICATED_USER": None,
}

# Publiczne API (/api/public/) woła przeglądarka z vendeck.com
CORS_URLS_REGEX = r"^/api/public/.*$"
CORS_ALLOWED_ORIGINS = _env_list("CORS_ALLOWED_ORIGINS", "https://vendeck.com https://www.vendeck.com")
if ENVMODE == "DEV":
    CORS_ALLOWED_ORIGINS += ["http://localhost:8080", "http://127.0.0.1:8080"]
CORS_ALLOW_METHODS = ("GET", "HEAD", "OPTIONS", "POST")
CORS_ALLOW_CREDENTIALS = False
CORS_PREFLIGHT_MAX_AGE = 86400
CORS_EXPOSE_HEADERS = ["Retry-After", "Content-Language"]

SPECTACULAR_SETTINGS = {
    "TITLE": "fabostore API",
    "DESCRIPTION": "API dla aplikacji fabo (zasilanie katalogu, pobieranie leadów) i publiczne API dla vendeck.com.",
    "VERSION": "1",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.IsAdminUser"],
    "SERVE_AUTHENTICATION": ["rest_framework.authentication.SessionAuthentication"],
}


# -----------------------------------------------------------------------------
# Celery
# -----------------------------------------------------------------------------

CELERY_BROKER_URL = _env_str("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_RESULT_BACKEND = _env_str("CELERY_RESULT_BACKEND", "redis://redis:6379/1")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_RESULT_EXPIRES = 3600
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_TASK_TIME_LIMIT = 300
CELERY_TASK_SOFT_TIME_LIMIT = 240
CELERY_WORKER_HIJACK_ROOT_LOGGER = False
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"
# Zadania stałe — DatabaseScheduler wpisuje je do bazy przy starcie celerybeat
CELERY_BEAT_SCHEDULE = {
    "leads-purge-expired": {
        "task": "apps.leads.tasks.purge_expired_leads_task",
        "schedule": crontab(hour=3, minute=15),
    },
    "users-purge-login-attempts": {
        "task": "apps.users.tasks.purge_old_login_attempts_task",
        "schedule": crontab(hour=3, minute=30),
    },
}


# -----------------------------------------------------------------------------
# E-mail
# -----------------------------------------------------------------------------

if ENVMODE == "DEV":
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
else:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"

EMAIL_HOST = _env_str("EMAIL_HOST", "localhost")
EMAIL_PORT = _env_int("EMAIL_PORT", 587)
EMAIL_USE_TLS = _env_bool("EMAIL_USE_TLS")
EMAIL_USE_SSL = _env_bool("EMAIL_USE_SSL")
EMAIL_HOST_USER = _env_str("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = _env_str("EMAIL_HOST_PASSWORD", "")
EMAIL_TIMEOUT = _env_int("EMAIL_TIMEOUT", 30)
DEFAULT_FROM_EMAIL = _env_str("DEFAULT_FROM_EMAIL", "VENDECK <no-reply@vendeck.com>")
SERVER_EMAIL = DEFAULT_FROM_EMAIL
# Adresy powiadamiane o nowym leadzie (spacje)
LEAD_NOTIFY_EMAILS = _env_list("LEAD_NOTIFY_EMAILS")
# Odpowiedzi klientów na potwierdzenie zgłoszenia (nadawca to no-reply) — skrzynka obsługi VENDECK
LEAD_REPLY_TO = _env_list("LEAD_REPLY_TO") or ["vendeck@aquavendo.com"]
# Języki, w których oferujemy skanowanie/pomiar łodzi — usługa tylko w Polsce (claim C008, log decyzji 2026-12-04)
SCAN_LANGUAGES = ("pl",)


# -----------------------------------------------------------------------------
# Mapa (Leaflet + OpenStreetMap) w formularzu leada
# -----------------------------------------------------------------------------

# Kafelki: domyślnie publiczne OSM (zasady uczciwego użycia); przy większym ruchu — płatny dostawca
MAP_TILE_URL = _env_str("MAP_TILE_URL", "https://tile.openstreetmap.org/{z}/{x}/{y}.png")
MAP_TILE_ATTRIBUTION = _env_str(
    "MAP_TILE_ATTRIBUTION", '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
)
MAP_DEFAULT_CENTER = (52.07, 19.48)  # środek Polski
MAP_DEFAULT_ZOOM = 6


# -----------------------------------------------------------------------------
# Polityka prywatności — dane administratora (puste = „[uzupełnij]” na stronie)
# -----------------------------------------------------------------------------

PRIVACY_CONTROLLER_NAME = _env_str("PRIVACY_CONTROLLER_NAME", "")
PRIVACY_CONTROLLER_ADDRESS = _env_str("PRIVACY_CONTROLLER_ADDRESS", "")
PRIVACY_CONTROLLER_TAX_ID = _env_str("PRIVACY_CONTROLLER_TAX_ID", "")
PRIVACY_CONTACT_EMAIL = _env_str("PRIVACY_CONTACT_EMAIL", "")
PRIVACY_CONTACT_PHONE = _env_str("PRIVACY_CONTACT_PHONE", "")
PRIVACY_HOSTING_PROVIDER = _env_str("PRIVACY_HOSTING_PROVIDER", "")
PRIVACY_EMAIL_PROVIDER = _env_str("PRIVACY_EMAIL_PROVIDER", "")
# Maks. okres przechowywania leada od ostatniego kontaktu (lata)
PRIVACY_LEAD_RETENTION_YEARS = _env_int("PRIVACY_LEAD_RETENTION_YEARS", 3)
PRIVACY_POLICY_UPDATED = _env_str("PRIVACY_POLICY_UPDATED", "2026-12-02")


# -----------------------------------------------------------------------------
# Antyspam formularza leada
# -----------------------------------------------------------------------------

LEAD_RATE_LIMIT_COUNT = _env_int("LEAD_RATE_LIMIT_COUNT", 5)
LEAD_RATE_LIMIT_WINDOW_SECONDS = _env_int("LEAD_RATE_LIMIT_WINDOW_SECONDS", 60 * 60)
# Bezpiecznik: wszystkie zgłoszenia w jednej godzinie; po przekroczeniu 429 i e-mail do LEAD_NOTIFY_EMAILS
LEAD_GLOBAL_LIMIT_PER_HOUR = _env_int("LEAD_GLOBAL_LIMIT_PER_HOUR", 30)
# Publiczne API: formularz wysłany szybciej niż po N s od pobrania tokenu = bot (udajemy sukces)
LEAD_MIN_FILL_SECONDS = _env_int("LEAD_MIN_FILL_SECONDS", 3)
# Ważność tokenu formularza (po tym czasie strona musi pobrać nowy)
LEAD_FORM_TOKEN_MAX_AGE_SECONDS = _env_int("LEAD_FORM_TOKEN_MAX_AGE_SECONDS", 24 * 3600)


# -----------------------------------------------------------------------------
# Logowanie
# -----------------------------------------------------------------------------

_LOG_LEVEL = (_env_str("LOG_LEVEL", "DEBUG" if DEBUG else "INFO") or "INFO").upper()
_LOG_DIR = _env_str("LOG_DIR")
_LOG_RETENTION_DAYS = _env_int("LOG_RETENTION_DAYS", 14)

_handlers = {
    "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
}
_default_handlers = ["console"]
if _LOG_DIR:
    os.makedirs(_LOG_DIR, exist_ok=True)
    _handlers["file"] = {
        "class": "logging.handlers.TimedRotatingFileHandler",
        "filename": os.path.join(_LOG_DIR, "app.log"),
        "when": "midnight",
        "backupCount": _LOG_RETENTION_DAYS,
        "encoding": "utf-8",
        "formatter": "verbose",
    }
    _handlers["file_error"] = {**_handlers["file"], "filename": os.path.join(_LOG_DIR, "error.log"), "level": "ERROR"}
    _default_handlers = ["console", "file", "file_error"]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "{asctime} {levelname} {name} {message}", "style": "{"},
    },
    "handlers": _handlers,
    "loggers": {
        "django": {"handlers": _default_handlers, "level": "INFO", "propagate": False},
        "celery": {"handlers": _default_handlers, "level": _LOG_LEVEL, "propagate": False},
        "apps": {"handlers": _default_handlers, "level": _LOG_LEVEL, "propagate": False},
        "common": {"handlers": _default_handlers, "level": _LOG_LEVEL, "propagate": False},
    },
    "root": {"handlers": _default_handlers, "level": _LOG_LEVEL},
}
