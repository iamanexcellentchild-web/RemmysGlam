"""
Django settings for the Remmy's Glam Cosmetics store.

Everything that differs between your computer and the live server is read from
environment variables. Locally they live in a `.env` file next to manage.py
(copy `.env.example`); on Render they are set under Environment.

The defaults are production-safe: DEBUG is OFF unless DJANGO_DEBUG=1 is set,
so visitors only ever see the friendly 404/500 pages, never a traceback.
"""
import os
from pathlib import Path
from urllib.parse import urlsplit

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Real environment variables (e.g. on Render) always win over the .env file.
load_dotenv(BASE_DIR / ".env", override=False)


def env_str(name, default=""):
    """Like os.environ.get, but a blank `NAME=` line in .env counts as unset."""
    return os.environ.get(name, "").strip() or default


def env_bool(name, default=False):
    value = os.environ.get(name, "").strip().lower()
    if not value:
        return default
    return value in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


def cloudinary_url_problem(url):
    """What's wrong with a CLOUDINARY_URL value, or None. Never repeats the secret.

    The cloudinary library only notices most of these on the first photo upload,
    deep inside a deploy; checking here stops the deploy at its first step instead.
    """
    if url != url.strip():
        return "has a space or line break at the start or end"
    if not url.startswith("cloudinary://"):
        return "must start with cloudinary:// (paste only the value: no CLOUDINARY_URL= and no quotes)"
    if "<" in url or ">" in url:
        return "still contains <placeholders> or angle brackets; put your real API key and secret in their place"
    parts = urlsplit(url)
    if not parts.username:
        return "is missing the API key (the number between cloudinary:// and the colon)"
    if not parts.password:
        return "is missing the API secret (between the colon and the @)"
    if not parts.hostname:
        return "is missing the cloud name (after the @)"
    return None


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------
DEBUG = env_bool("DJANGO_DEBUG", default=False)

SECRET_KEY = env_str("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY is not set. Add it to .env (see .env.example) "
            "or to your host's environment variables."
        )
    SECRET_KEY = "dev-only-insecure-key"  # only ever used while DEBUG is on

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS") or ["localhost", "127.0.0.1"]
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# Render sets this automatically to your *.onrender.com hostname.
if env_str("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(env_str("RENDER_EXTERNAL_HOSTNAME"))

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "shop",
    "accounts",
    "dashboard",
]

cloudinary_credentials = {
    "CLOUD_NAME": env_str("CLOUDINARY_CLOUD_NAME"),
    "API_KEY": env_str("CLOUDINARY_API_KEY"),
    "API_SECRET": env_str("CLOUDINARY_API_SECRET"),
}
if env_str("CLOUDINARY_URL"):
    problem = cloudinary_url_problem(os.environ["CLOUDINARY_URL"])
    if problem:
        raise ImproperlyConfigured(
            f"CLOUDINARY_URL {problem}. It should look like "
            "cloudinary://API_KEY:API_SECRET@CLOUD_NAME (Cloudinary: Settings > API Keys)."
        )
USE_CLOUDINARY = bool(env_str("CLOUDINARY_URL")) or all(cloudinary_credentials.values())
if USE_CLOUDINARY:
    # Cloudinary stores uploaded photos only; WhiteNoise serves CSS/JS. Keep these AFTER
    # django.contrib.staticfiles: listed before it, cloudinary_storage replaces Django's
    # collectstatic with one that crashes on Django 5.1+ and never copies WhiteNoise's files.
    INSTALLED_APPS += ["cloudinary_storage", "cloudinary"]
    if all(cloudinary_credentials.values()):
        CLOUDINARY_STORAGE = cloudinary_credentials

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "remmysglam.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "shop.context_processors.store",
            ],
        },
    },
]

WSGI_APPLICATION = "remmysglam.wsgi.application"

# ---------------------------------------------------------------------------
# Database: SQLite locally, PostgreSQL (Neon) when DATABASE_URL is set.
# ---------------------------------------------------------------------------
DATABASES = {
    "default": dj_database_url.parse(
        env_str("DATABASE_URL", f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
        conn_max_age=600,
        conn_health_checks=True,
    )
}
# Hosted Postgres must use TLS. Only Postgres understands sslmode; passing it
# to SQLite crashes the connection, so it is added for Postgres only.
if DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql" and not DEBUG:
    DATABASES["default"].setdefault("OPTIONS", {}).setdefault("sslmode", "require")
# Neon's pooled connection string ("-pooler" in the host) goes through PgBouncer in
# transaction mode, which can't keep Django's server-side cursors open between queries.
if "-pooler." in DATABASES["default"].get("HOST", ""):
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Lagos"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static files (WhiteNoise) and uploaded media (Cloudinary in production)
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

STORAGES = {
    "default": {
        "BACKEND": (
            "cloudinary_storage.storage.MediaCloudinaryStorage"
            if USE_CLOUDINARY else "django.core.files.storage.FileSystemStorage"
        ),
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------
# Customers can log in with their username OR their email address.
AUTHENTICATION_BACKENDS = ["accounts.backends.EmailOrUsernameBackend"]

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "shop:home"
LOGOUT_REDIRECT_URL = "accounts:login"

# Slow down password guessing: after this many wrong passwords for the same
# username/email, that login is paused for LOGIN_LOCKOUT_SECONDS.
LOGIN_MAX_FAILURES = 5
LOGIN_LOCKOUT_SECONDS = 15 * 60

# Password-reset links (emailed, or created by staff in the dashboard) expire after 3 days.
PASSWORD_RESET_TIMEOUT = 3 * 24 * 60 * 60

# ---------------------------------------------------------------------------
# Email (password-reset links). Without EMAIL_HOST, emails are printed to the
# server log instead of sent, which is handy locally. For Gmail: EMAIL_HOST=smtp.gmail.com,
# EMAIL_HOST_USER=<the gmail address>, EMAIL_HOST_PASSWORD=<a Google "app password">.
# ---------------------------------------------------------------------------
EMAIL_HOST = env_str("EMAIL_HOST")
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend" if EMAIL_HOST
    else "django.core.mail.backends.console.EmailBackend"
)
EMAIL_PORT = int(env_str("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env_str("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = env_str("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", default=True)
EMAIL_TIMEOUT = 15
DEFAULT_FROM_EMAIL = env_str("DEFAULT_FROM_EMAIL", f"Remmy's Glam <{EMAIL_HOST_USER or 'no-reply@localhost'}>")

CART_SESSION_ID = "cart"

# ---------------------------------------------------------------------------
# Security. HTTPS hardening is on whenever DEBUG is off. Set DJANGO_HTTPS=0
# only to try a DEBUG-off copy at http://127.0.0.1 on your own computer.
# ---------------------------------------------------------------------------
USE_HTTPS = env_bool("DJANGO_HTTPS", default=not DEBUG)
if USE_HTTPS:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")  # Render terminates TLS
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # Start small; raise to 31536000 (1 year) once the domain is settled on HTTPS.
    SECURE_HSTS_SECONDS = int(env_str("DJANGO_HSTS_SECONDS", "3600"))

# ---------------------------------------------------------------------------
# Logging. With DEBUG off, Django's defaults print nothing about crashes, so
# send errors (with tracebacks) to the console, where Render's Logs tab shows them.
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": env_str("DJANGO_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
    },
}

# ---------------------------------------------------------------------------
# Store details shown across the site. Change these (or set the env vars).
# WhatsApp number: international format, digits only, e.g. 2348012345678
# ---------------------------------------------------------------------------
STORE = {
    "name": "Remmy's Glam",
    "full_name": "Remmy's Glam Cosmetics",
    "tagline": "Skincare made for your skin type",
    "whatsapp": env_str("STORE_WHATSAPP", "2348133030700"),
    "phone_display": env_str("STORE_PHONE_DISPLAY", "+234 813 303 0700"),
    "email": env_str("STORE_EMAIL", "remilekunogwu2018@gmail.com"),
    "reg_no": "8888466",
    "instagram": env_str("STORE_INSTAGRAM", "https://instagram.com/"),
    "tiktok": env_str("STORE_TIKTOK", "https://tiktok.com/"),
    "facebook": env_str("STORE_FACEBOOK"),  # empty hides the icon
    "location": env_str("STORE_LOCATION", "Nigeria"),
}
