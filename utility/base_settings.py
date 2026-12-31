"""Django settings for local development and conventional WSGI deployments.

All deployment-specific values are read from the process environment. The
development defaults keep a fresh checkout runnable; production startup requires
an explicit secret and allowed-host list.
"""

import os
import re
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


IS_RENDER = _env_bool("RENDER", False)
DEBUG = _env_bool("DJANGO_DEBUG", not IS_RENDER)
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is false.")
    SECRET_KEY = "django-insecure-local-development-only"
elif not DEBUG and (len(SECRET_KEY) < 50 or SECRET_KEY.startswith("django-insecure-")):
    raise ImproperlyConfigured("Production requires a strong DJANGO_SECRET_KEY.")

ALLOWED_HOSTS = _env_list(
    "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]" if DEBUG else ""
)
if IS_RENDER:
    render_hostname = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip().lower()
    if render_hostname:
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.onrender\.com", render_hostname):
            raise ImproperlyConfigured("RENDER_EXTERNAL_HOSTNAME must be an exact onrender.com hostname.")
        if render_hostname not in ALLOWED_HOSTS:
            ALLOWED_HOSTS.append(render_hostname)
if not DEBUG and (not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS):
    raise ImproperlyConfigured(
        "Configure explicit allowed hosts through DJANGO_ALLOWED_HOSTS or RENDER_EXTERNAL_HOSTNAME."
    )

CSRF_TRUSTED_ORIGINS = _env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
_google_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
_google_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
GOOGLE_OAUTH_ENABLED = bool(_env_bool("GOOGLE_OAUTH_ENABLED", False) and _google_id and _google_secret)
GOOGLE_ONLY_SIGN_IN = _env_bool("GOOGLE_ONLY_SIGN_IN", True)
GOOGLE_PLACES_ENABLED = _env_bool("GOOGLE_PLACES_ENABLED", False)
GOOGLE_PLACES_API_KEY = os.environ.get("GOOGLE_PLACES_API_KEY", "").strip()
GOOGLE_PLACES_DAILY_LIMIT = min(100, max(0, int(os.environ.get("GOOGLE_PLACES_DAILY_LIMIT", "80"))))
ACCOUNT_EMAIL_VERIFICATION = "none"
SOCIALACCOUNT_ADAPTER = "users.google_auth.GoogleIdentityAdapter"
SOCIALACCOUNT_EMAIL_AUTHENTICATION = False
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = False
SOCIALACCOUNT_STORE_TOKENS = False
SOCIALACCOUNT_PROVIDERS = {"google": {
    "SCOPE": ["openid", "email", "profile"], "OAUTH_PKCE_ENABLED": True,
    "APP": {"client_id": _google_id, "secret": _google_secret},
}} if GOOGLE_OAUTH_ENABLED else {}

INSTALLED_APPS = [
    "subscriptions",
    "trips",
    "food_explorer",
    "qr_maker.apps.QrMakerConfig",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "extract",
    "plagiarism",
    "api",
    "rest_framework",
    "fetch_data",
    "quotegenerator",
    "convertor",
    "mealrecipes",
    "users.apps.UsersConfig",
    "calories_tracker",
    "expense_tracker",
    "quiz",
]

MIDDLEWARE = [
    "utility.workspace_recovery.WorkspaceSchemaRecovery",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "utility.upload_limits.MultipartSizeLimit",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "utility.temp_files.StudioTemporaryFiles",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "utility.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "users.context_processors.common_context",
                "users.google_auth.google_context",
            ],
        },
    }
]

WSGI_APPLICATION = "utility.wsgi.application"
ASGI_APPLICATION = "utility.asgi.application"

def _database(variable):
    url = os.environ.get(variable, "").strip()
    if not url:
        raise ImproperlyConfigured(f"Set {variable} to a PostgreSQL connection URL.")
    try:
        parsed = urlsplit(url)
        database = unquote(parsed.path.removeprefix("/"))
        port = parsed.port or 5432
    except ValueError:
        raise ImproperlyConfigured("Invalid PostgreSQL connection URL.") from None
    if parsed.scheme not in {"postgresql", "postgres"} or not parsed.hostname or not database or parsed.fragment:
        raise ImproperlyConfigured("Set a valid PostgreSQL connection URL.")
    args = parse_qs(parsed.query)
    if args.get("sslmode", ["verify-full"])[0] not in ("require", "verify-full", "verify-ca"):
        raise ImproperlyConfigured("The PostgreSQL connection must use TLS verification.")
    if variable == "VERSATOOLBOX_DATABASE_POOLED_URL" and parsed.hostname.endswith(".neon.tech") and "-pooler." not in parsed.hostname:
        raise ImproperlyConfigured("Use the Neon pooled endpoint for application traffic.")
    if variable == "VERSATOOLBOX_DATABASE_DIRECT_URL" and "-pooler." in parsed.hostname:
        raise ImproperlyConfigured("Use the direct PostgreSQL endpoint for administration.")
    default_ca = "system"
    if os.name == "nt":
        from requests import certs
        default_ca = certs.where()
    options = {"sslmode": "verify-full", "sslrootcert": args.get("sslrootcert", [default_ca])[0],
               "connect_timeout": 5, "channel_binding": "require"}
    return {
        "ENGINE": "django.db.backends.postgresql", "NAME": database,
        "USER": unquote(parsed.username or ""), "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname, "PORT": port, "OPTIONS": options,
        "CONN_MAX_AGE": 0, "DISABLE_SERVER_SIDE_CURSORS": True,
    }


AUTH_USER_MODEL = "users.CustomUser"
AUTHENTICATION_BACKENDS = [
    "users.backends.CustomUserAuthentication",
    "django.contrib.auth.backends.ModelBackend",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
COMPRESSED_STATIC_STORAGE = {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"}
REPORT_ATTACHMENTS_ENABLED = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SESSION_ENGINE = "django.contrib.sessions.backends.db"

# Resource limits apply before feature-specific document checks.
MAX_UPLOAD_SIZE = int(os.environ.get("VERSATOOLBOX_MAX_UPLOAD_SIZE", 10 * 1024 * 1024))
STUDIO_TEMP_ROOT = os.environ.get("VERSATOOLBOX_TEMP_ROOT")
STUDIO_TEMP_RETENTION_SECONDS = int(os.environ.get("VERSATOOLBOX_TEMP_RETENTION_SECONDS", 1800))
if not 1 <= STUDIO_TEMP_RETENTION_SECONDS <= 1800:
    raise ImproperlyConfigured("VERSATOOLBOX_TEMP_RETENTION_SECONDS must be between 1 and 1800.")
MAX_DOCUMENT_PAGES = int(os.environ.get("VERSATOOLBOX_MAX_DOCUMENT_PAGES", 100))
IMAGE_STUDIO_MAX_FILES = min(20, max(1, int(os.environ.get("VERSATOOLBOX_IMAGE_STUDIO_MAX_FILES", 10))))
IMAGE_STUDIO_BATCH_SECONDS = max(1, int(os.environ.get("VERSATOOLBOX_IMAGE_STUDIO_BATCH_SECONDS", 30)))
MAX_IMAGE_PIXELS = int(os.environ.get("VERSATOOLBOX_MAX_IMAGE_PIXELS", 20_000_000))
MAX_CONVERSION_TOTAL_PIXELS = int(
    os.environ.get("VERSATOOLBOX_MAX_CONVERSION_TOTAL_PIXELS", 40_000_000)
)
MAX_CONVERSION_OUTPUT_SIZE = int(
    os.environ.get("VERSATOOLBOX_MAX_CONVERSION_OUTPUT_SIZE", 50 * 1024 * 1024)
)
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_SIZE

SECURE_SSL_REDIRECT = _env_bool("DJANGO_SECURE_SSL_REDIRECT", not DEBUG)
SESSION_COOKIE_SECURE = _env_bool("DJANGO_SESSION_COOKIE_SECURE", not DEBUG)
CSRF_COOKIE_SECURE = _env_bool("DJANGO_CSRF_COOKIE_SECURE", not DEBUG)
SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "0"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = _env_bool("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", False)
SECURE_HSTS_PRELOAD = _env_bool("DJANGO_SECURE_HSTS_PRELOAD", False)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
if _env_bool("DJANGO_TRUST_X_FORWARDED_PROTO", False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
