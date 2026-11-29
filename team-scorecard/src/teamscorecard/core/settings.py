import os
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured
from psycopg import ProgrammingError
from psycopg.conninfo import conninfo_to_dict

BASE_DIR = Path(__file__).resolve().parents[3]
APP_ENV = os.environ.get("APP_ENV", "development")
DEPLOYED_IMAGES = {key: os.environ.get(key, "") for key in ("TSC_IMAGE", "TSC_POSTGRES_IMAGE", "CADDY_IMAGE")}
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
SECRET_KEY_FALLBACKS = list(filter(None, os.environ.get("DJANGO_SECRET_KEY_FALLBACKS", "").split(",")))
DEBUG = False
APP_DOMAIN = os.environ.get("APP_DOMAIN", "localhost")
APP_BASE_URL = os.environ.get("APP_BASE_URL", "https://localhost")
ALLOWED_HOSTS = [APP_DOMAIN, "localhost", "127.0.0.1", "testserver"]
CSRF_TRUSTED_ORIGINS = [APP_BASE_URL]
ROOT_URLCONF = "teamscorecard.core.urls"
ASGI_APPLICATION = "teamscorecard.core.asgi.application"
AUTH_USER_MODEL = "accounts.User"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
LANGUAGE_CODE = "en"
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "django.contrib.postgres",
    "allauth",
    "allauth.account",
    "allauth.mfa",
    "allauth.usersessions",
    "pgtrigger",
    "pghistory",
    "procrastinate.contrib.django",
    *[
        f"teamscorecard.{name}"
        for name in (
            "core",
            "accounts",
            "org",
            "daylog",
            "schedule",
            "skills",
            "scorecards",
            "career",
            "notify",
            "jobs",
            "analytics",
            "myday",
            "console",
            "assistant",
            "api",
            "setup",
        )
    ],
]
MIDDLEWARE = [
    "teamscorecard.core.middleware.SecurityEnvelope",
    "django.middleware.security.SecurityMiddleware",
    "teamscorecard.core.static.StaticMiddleware",
    "teamscorecard.accounts.middleware.WorkspaceSessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "teamscorecard.accounts.middleware.AccessGate",
    "pghistory.middleware.HistoryMiddleware",
]
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "src/teamscorecard/templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "teamscorecard.core.context.shell",
            ]
        },
    }
]
database_url = os.environ["DATABASE_URL"]
if urlsplit(database_url).scheme not in {"postgres", "postgresql"}:
    raise ImproperlyConfigured("PostgreSQL is required; alternate database engines are forbidden.")
try:
    db = conninfo_to_dict(database_url)
except ProgrammingError:
    raise ImproperlyConfigured("DATABASE_URL must be a valid PostgreSQL connection URL.") from None
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": db.pop("dbname", ""),
        "USER": db.pop("user", ""),
        "PASSWORD": db.pop("password", ""),
        "HOST": db.pop("host", ""),
        "PORT": db.pop("port", 5432),
        "CONN_MAX_AGE": 0,
        "OPTIONS": {"connect_timeout": 5, **db},
    }
}
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
ACCOUNT_ADAPTER = "teamscorecard.accounts.adapter.InviteOnlyAdapter"
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_RATE_LIMITS = {"login_failed": "5/5m/key,20/10m/ip", "reset_password": "3/1h/key,10/1h/ip"}
ACCOUNT_REAUTHENTICATION_TIMEOUT = 600
ACCOUNT_SESSION_REMEMBER = False
MFA_SUPPORTED_TYPES = ["totp", "webauthn", "recovery_codes"]
MFA_PASSKEY_LOGIN_ENABLED = True
MFA_RECOVERY_CODE_COUNT = 10
MFA_TOTP_ISSUER = "Team ScoreCard"
MFA_ADAPTER = "teamscorecard.accounts.mfa.EncryptedMFAAdapter"
MFA_ENCRYPTION_KEYS = list(filter(None, os.environ.get("MFA_ENCRYPTION_KEYS", "").split(",")))
USERSESSIONS_TRACK_ACTIVITY = True
CACHES: dict[str, dict[str, object]] = {
    "default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "tsc_cache"}
}
CACHES["analytics"] = {
    "BACKEND": "django.core.cache.backends.db.DatabaseCache",
    "LOCATION": "tsc_analytics_cache",
    "TIMEOUT": 300,
    "OPTIONS": {"MAX_ENTRIES": 1000},
}
LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/accounts/login/"
PASSWORD_RESET_TIMEOUT = 3600
SESSION_COOKIE_NAME = "__Host-sessionid"
CSRF_COOKIE_NAME = "__Host-csrftoken"
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_IDLE_MINUTES = int(os.environ.get("SESSION_IDLE_MINUTES", "60"))
SESSION_MAX_HOURS = int(os.environ.get("SESSION_MAX_HOURS", "12"))
SESSION_COOKIE_AGE = SESSION_MAX_HOURS * 3600
SECURE_SSL_REDIRECT = True
# The web service is reachable only from the trusted reverse proxy.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = DATA_UPLOAD_MAX_MEMORY_SIZE
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "src/teamscorecard/static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "true").lower() == "true"
EMAIL_TIMEOUT = 15
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "")
OPS_MAILBOX = os.environ.get("OPS_MAILBOX", "")
ASSISTANT_ENABLED = os.environ.get("ASSISTANT_ENABLED", "false").lower() == "true"
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "")
LLM_MODEL = os.environ.get("LLM_MODEL", "")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_TIMEOUT_SECONDS = int(os.environ.get("LLM_TIMEOUT_SECONDS", "20"))
CHAT_PROVIDER = os.environ.get("CHAT_PROVIDER", "none")
OUTBOUND_HOSTS = list(filter(None, os.environ.get("OUTBOUND_HOSTS", "").split(",")))
VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY", "")
VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY", "")
VAPID_SUBJECT = os.environ.get("VAPID_SUBJECT", "")
PROCRASTINATE_ON_APP_READY = False
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "pythonjsonlogger.json.JsonFormatter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {"teamscorecard.request": {"handlers": ["console"], "level": "INFO", "propagate": False}},
}
