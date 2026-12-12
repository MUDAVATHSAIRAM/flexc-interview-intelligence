"""Local development settings."""
from .base import *  # noqa: F401,F403
from .base import env, env_bool

DEBUG = env_bool("DJANGO_DEBUG", True)
if not SECRET_KEY:  # noqa: F405
    # Development only. Production refuses to start without DJANGO_SECRET_KEY.
    SECRET_KEY = "dev-insecure-change-me-" + "x" * 32
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SHOW_DEV_LINKS = env_bool("SHOW_DEV_LINKS", True)
