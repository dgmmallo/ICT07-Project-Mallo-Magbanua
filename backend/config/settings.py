
"""
Django settings for the OJT Manager (ICT 07 senior project).

Supports:
- Local development using XAMPP MySQL
- Production deployment using Railway MySQL
- Environment variables through .env
- WhiteNoise static file serving
- Custom User model and Role-Based Access Control
- Secure production settings
"""

import os
from pathlib import Path

from dotenv import load_dotenv


# ----------------------------------------------------------------
# PATH CONFIGURATION
# ----------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent

# Load .env for local development.
# Railway provides environment variables directly.
load_dotenv(PROJECT_ROOT / ".env")


# ----------------------------------------------------------------
# ENVIRONMENT HELPERS
# ----------------------------------------------------------------

def env_bool(name, default=False):
    return os.getenv(
        name, str(default)
    ).strip().lower() in ("1", "true", "yes", "on")


# ----------------------------------------------------------------
# CORE / SECRETS
# ----------------------------------------------------------------

SECRET_KEY = os.getenv("SECRET_KEY", "")

DEBUG = env_bool("DEBUG", True)

if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "local-development-key"
    else:
        raise RuntimeError(
            "SECRET_KEY is missing. Set a secure SECRET_KEY "
            "in your production environment."
        )


# ----------------------------------------------------------------
# ALLOWED HOSTS
# ----------------------------------------------------------------

ALLOWED_HOSTS = [
    "localhost",
    "127.0.0.1",
    ".railway.app",
]

extra_hosts = os.getenv("ALLOWED_HOSTS", "")

if extra_hosts:
    ALLOWED_HOSTS.extend([
        host.strip()
        for host in extra_hosts.split(",")
        if host.strip()
    ])


# ----------------------------------------------------------------
# APPLICATIONS
# ----------------------------------------------------------------

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    "app",
]


# ----------------------------------------------------------------
# MIDDLEWARE
# ----------------------------------------------------------------

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",

    "whitenoise.middleware.WhiteNoiseMiddleware",

    "django.contrib.sessions.middleware.SessionMiddleware",

    "django.middleware.common.CommonMiddleware",

    "django.middleware.csrf.CsrfViewMiddleware",

    "django.contrib.auth.middleware.AuthenticationMiddleware",

    "app.middleware.RoleBasedAccessMiddleware",

    "django.contrib.messages.middleware.MessageMiddleware",

    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


# ----------------------------------------------------------------
# URL CONFIGURATION
# ----------------------------------------------------------------

ROOT_URLCONF = "config.urls"


# ----------------------------------------------------------------
# TEMPLATES
# ----------------------------------------------------------------

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",

        "DIRS": [
            PROJECT_ROOT / "templates"
        ],

        "APP_DIRS": True,

        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]


# ----------------------------------------------------------------
# WSGI / ASGI
# ----------------------------------------------------------------

WSGI_APPLICATION = "config.wsgi.application"

ASGI_APPLICATION = "config.asgi.application"


# ----------------------------------------------------------------
# DATABASE CONFIGURATION
# ----------------------------------------------------------------

DB_ENGINE = os.getenv("DB_ENGINE", "mysql").lower()

if DB_ENGINE == "sqlite":

    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

else:

    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",

            "NAME": os.getenv(
                "MYSQLDATABASE",
                "ojt_manager_db"
            ),

            "USER": os.getenv(
                "MYSQLUSER",
                "root"
            ),

            "PASSWORD": os.getenv(
                "MYSQLPASSWORD",
                ""
            ),

            "HOST": os.getenv(
                "MYSQLHOST",
                "127.0.0.1"
            ),

            "PORT": os.getenv(
                "MYSQLPORT",
                "3306"
            ),

            "OPTIONS": {
                "charset": "utf8mb4",
            },

            "CONN_MAX_AGE": 60,
        }
    }


# ----------------------------------------------------------------
# AUTHENTICATION / CUSTOM USER MODEL
# ----------------------------------------------------------------

AUTH_USER_MODEL = "app.User"


# ----------------------------------------------------------------
# PASSWORD HASHING
# ----------------------------------------------------------------

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]


# ----------------------------------------------------------------
# PASSWORD VALIDATION
# ----------------------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },

    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {
            "min_length": 8
        }
    },

    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"
    },

    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"
    },
]


# ----------------------------------------------------------------
# LOGIN / LOGOUT CONFIGURATION
# ----------------------------------------------------------------

LOGIN_URL = "login"

LOGIN_REDIRECT_URL = "home"

LOGOUT_REDIRECT_URL = "login"


# ----------------------------------------------------------------
# ROLE-BASED ACCESS CONTROL
# ----------------------------------------------------------------

RBAC_RULES = {
    "/student/": {"STUDENT"},
    "/advisor/": {"ADVISOR"},
    "/api/student/": {"STUDENT"},
    "/api/advisor/": {"ADVISOR"},
}

RBAC_PUBLIC_PREFIXES = (
    "/accounts/login/",
    "/accounts/register/",
    "/static/",
    "/admin/",
)


# ----------------------------------------------------------------
# SECURITY HARDENING
# ----------------------------------------------------------------

SESSION_COOKIE_HTTPONLY = True

SESSION_COOKIE_SAMESITE = "Lax"

CSRF_COOKIE_SAMESITE = "Lax"

SECURE_CONTENT_TYPE_NOSNIFF = True

X_FRAME_OPTIONS = "DENY"

SECURE_REFERRER_POLICY = "same-origin"


# CSRF trusted origins.
# Example:
# https://your-ojt-manager.up.railway.app

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CSRF_TRUSTED_ORIGINS", ""
    ).split(",")
    if origin.strip()
]


# Production-only security settings.

if not DEBUG:

    SESSION_COOKIE_SECURE = True

    CSRF_COOKIE_SECURE = True

    SECURE_SSL_REDIRECT = True

    # Railway reverse proxy HTTPS configuration.
    SECURE_PROXY_SSL_HEADER = (
        "HTTP_X_FORWARDED_PROTO",
        "https",
    )

    SECURE_HSTS_SECONDS = 31536000


# ----------------------------------------------------------------
# INTERNATIONALIZATION / TIMEZONE
# ----------------------------------------------------------------

LANGUAGE_CODE = "en-us"

TIME_ZONE = "Asia/Manila"

USE_I18N = True

USE_TZ = True


# ----------------------------------------------------------------
# STATIC FILE CONFIGURATION
# ----------------------------------------------------------------

STATIC_URL = "/static/"

STATICFILES_DIRS = [
    PROJECT_ROOT / "static"
]

STATIC_ROOT = BASE_DIR / "staticfiles"


# WhiteNoise static file storage.

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },

    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}


# ----------------------------------------------------------------
# MEDIA FILE CONFIGURATION
# ----------------------------------------------------------------

MEDIA_URL = "/media/"

MEDIA_ROOT = PROJECT_ROOT / "media"


# IMPORTANT:
# Configure persistent storage for uploaded PDF reports
# before relying on production media uploads.
# Railway's temporary application filesystem is not persistent.


# ----------------------------------------------------------------
# DEFAULT PRIMARY KEY
# ----------------------------------------------------------------

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ----------------------------------------------------------------
# LOGIN RATE LIMITING / AUDIT
# ----------------------------------------------------------------

LOGIN_MAX_FAILED = int(
    os.getenv("LOGIN_MAX_FAILED", "5")
)

LOGIN_MAX_FAILED_PER_IP = int(
    os.getenv("LOGIN_MAX_FAILED_PER_IP", "20")
)

LOGIN_LOCKOUT_MINUTES = int(
    os.getenv("LOGIN_LOCKOUT_MINUTES", "15")
)


# ----------------------------------------------------------------
# PROXY CONFIGURATION
# ----------------------------------------------------------------

TRUST_PROXY_HEADERS = env_bool(
    "TRUST_PROXY_HEADERS",
    False
)
