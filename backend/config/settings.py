import os
from pathlib import Path
from urllib.parse import urlsplit
import dj_database_url
from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
if not os.getenv("RENDER"):
    load_dotenv(BASE_DIR / ".env")
DEV = not os.getenv("RENDER") and os.getenv("NOOR_ENV") == "development"
DEBUG = DEV and os.getenv("DEBUG") == "1"
SECRET_KEY = os.environ["SECRET_KEY"]
if not SECRET_KEY or (not DEV and (
    len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5 or SECRET_KEY.startswith("django-insecure-")
)):
    raise ImproperlyConfigured("Use a random secret of at least 50 characters")


def csv_setting(name, default=""):
    return [value.strip() for value in os.getenv(name, default).split(",") if value.strip()]


ALLOWED_HOSTS = csv_setting("ALLOWED_HOSTS", "localhost,127.0.0.1" if DEV else "")
CSRF_TRUSTED_ORIGINS = csv_setting("CSRF_TRUSTED_ORIGINS")
FRONTEND_ORIGIN = os.environ["FRONTEND_ORIGIN"].rstrip("/")
if not DEV:
    origin = urlsplit(FRONTEND_ORIGIN)
    if (
        origin.scheme != "https"
        or not origin.hostname
        or origin.username is not None
        or origin.path or origin.query or origin.fragment
        or "*" in origin.netloc
        or any(c.isspace() for c in origin.netloc)
    ):
        raise ImproperlyConfigured("FRONTEND_ORIGIN must be an exact HTTPS origin")
    if FRONTEND_ORIGIN not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(FRONTEND_ORIGIN)
    render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
    if render_host:
        ALLOWED_HOSTS.extend([render_host, origin.hostname])
    if not ALLOWED_HOSTS or any("*" in host or host.startswith(".") for host in ALLOWED_HOSTS):
        raise ImproperlyConfigured("Set explicit production hosts")

DATABASES = {
    "default": dj_database_url.parse(os.environ["DATABASE_URL"], conn_max_age=0)
}
if not DEV:
    if DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
        raise ImproperlyConfigured("PostgreSQL required")
    # Bound connection reuse for production WSGI workers.
    DATABASES["default"].update(
        CONN_MAX_AGE=int(os.getenv("DB_CONN_MAX_AGE", "60")),
        CONN_HEALTH_CHECKS=True,
    )
    if DATABASES["default"]["CONN_MAX_AGE"] < 0:
        raise ImproperlyConfigured("DB_CONN_MAX_AGE must be nonnegative")
    opts = DATABASES["default"].setdefault("OPTIONS", {})
    opts.setdefault("connect_timeout", 5)
    if opts.setdefault("sslmode", "require") not in (
        "require",
        "verify-ca",
        "verify-full",
    ):
        raise ImproperlyConfigured("PostgreSQL TLS required")
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.messages",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "accounts",
    "library",
    "worship",
    "personal",
    "editorial",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "config.api.Lifetime",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    }
]
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
USE_TZ = True
TIME_ZONE = "UTC"
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("bn", "বাংলা")]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.Member"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + v}
    for v in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]
SESSION_COOKIE_AGE = 86400
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = not DEV
SECURE_PROXY_SSL_HEADER = None if DEV else ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 0 if DEV else 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_PRELOAD = not DEV
SECURE_REFERRER_POLICY = "same-origin"
DATA_UPLOAD_MAX_MEMORY_SIZE = 65536
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["config.auth.Session"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_RENDERER_CLASSES": ["config.render.Envelope"],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "config.auth.StaffRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "120/min",
        "user": "240/min",
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "NUM_PROXIES": 0,
}
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "noor_cache",
    }
}
SPECTACULAR_SETTINGS = {
    "TITLE": "NOOR API",
    "VERSION": "1.0",
    "SWAGGER_UI_DIST": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
}
CSRF_FAILURE_VIEW = "config.api.csrf_failure"

if not DEV:
    DATABASES["default"]["OPTIONS"]["options"] = "-c search_path=noor"
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
