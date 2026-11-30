"""
Django settings for the OJT Manager (ICT 07 senior project).
All secrets/flags come from the .env file (see .env.example).
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent      # project-root/backend
PROJECT_ROOT = BASE_DIR.parent                          # project-root

load_dotenv(PROJECT_ROOT / ".env")


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


# ---------------------------------------------------------------- core / secrets
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]

if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "insecure-dev-only-key"   # only ever used when DEBUG=True
    else:
        raise RuntimeError("DJANGO_SECRET_KEY is missing. Copy .env.example to .env and set it.")

# ---------------------------------------------------------------- apps
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "app",  # our application (backend/app)
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",                 # CSRF protection
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "app.middleware.RoleBasedAccessMiddleware",                  # custom RBAC (needs request.user)
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [PROJECT_ROOT / "templates"],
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

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------- database
DB_ENGINE = os.getenv("DB_ENGINE", "mysql").lower()

if DB_ENGINE == "sqlite":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql" if DB_ENGINE.startswith("postgres") else "django.db.backends.mysql",
            "NAME": os.getenv("DB_NAME", "ojt_manager_db"),
            "USER": os.getenv("DB_USER", "root"),
            "PASSWORD": os.getenv("DB_PASSWORD", ""),
            "HOST": os.getenv("DB_HOST", "127.0.0.1"),
            "PORT": os.getenv("DB_PORT", "3306"),
            **({"OPTIONS": {"charset": "utf8mb4"}} if not DB_ENGINE.startswith("postgres") else {}),
        }
    }

# ---------------------------------------------------------------- auth / passwords
AUTH_USER_MODEL = "app.User"

# PBKDF2 (salted, SHA-256) is the primary hasher - satisfies the "bcrypt or PBKDF2 with salt" rule.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

# RBAC: URL prefix -> roles allowed. Used by app.middleware.RoleBasedAccessMiddleware.
# Add new prefixes here as you build features; anything not listed only needs a logged-in user.
RBAC_RULES = {
    "/student/": {"STUDENT"},
    "/advisor/": {"ADVISOR"},
    "/api/student/": {"STUDENT"},
    "/api/advisor/": {"ADVISOR"},
}
RBAC_PUBLIC_PREFIXES = ("/accounts/login/", "/accounts/register/", "/static/", "/admin/")

# ---------------------------------------------------------------- security hardening
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
if not DEBUG:  # production-only flags (need HTTPS)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000

# ---------------------------------------------------------------- i18n / static / media
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [PROJECT_ROOT / "static"]
STATIC_ROOT = PROJECT_ROOT / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = PROJECT_ROOT / "media"          # weekly PDF reports go here (later sprint)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------- login rate limiting / audit
LOGIN_MAX_FAILED = int(os.getenv("LOGIN_MAX_FAILED", "5"))                  # per username + IP
LOGIN_MAX_FAILED_PER_IP = int(os.getenv("LOGIN_MAX_FAILED_PER_IP", "20"))   # per IP, any username
LOGIN_LOCKOUT_MINUTES = int(os.getenv("LOGIN_LOCKOUT_MINUTES", "15"))
TRUST_PROXY_HEADERS = env_bool("TRUST_PROXY_HEADERS", False)                # only True behind your own proxy
