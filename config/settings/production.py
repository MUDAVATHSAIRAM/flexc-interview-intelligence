"""Production settings: secure defaults, everything sensitive from the environment."""
from .base import *  # noqa: F401,F403
from .base import env, env_bool, env_int, env_list
from django.core.exceptions import ImproperlyConfigured

DEBUG = False
if not SECRET_KEY or SECRET_KEY.startswith("dev-insecure") or len(SECRET_KEY) < 40:  # noqa: F405
    raise ImproperlyConfigured("A strong DJANGO_SECRET_KEY (40+ characters) is required in production.")
if DB_ENGINE != "postgresql":  # noqa: F405
    raise ImproperlyConfigured("PostgreSQL is required in production.")
if not env("DB_PASSWORD"):
    raise ImproperlyConfigured("DB_PASSWORD is required in production.")
if not ALLOWED_HOSTS:  # noqa: F405
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS is required in production.")

SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SHOW_DEV_LINKS = False
