"""Isolated local demo. No existing PostgreSQL or SMTP connections are used."""
import os

from .development import *  # noqa: F401,F403
from .development import BASE_DIR, sqlite_database

DB_ENGINE = "sqlite"
DATABASES = {"default": sqlite_database(BASE_DIR / "db.sqlite3")}
PRIVATE_MEDIA_ROOT = MEDIA_ROOT = BASE_DIR / "private_media" / "sqlite_demo"
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
APP_BASE_URL = f"http://127.0.0.1:{int(os.environ.get('FLEXC_DEMO_PORT', '8000'))}"
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]
DEBUG = True
SHOW_DEV_LINKS = True
