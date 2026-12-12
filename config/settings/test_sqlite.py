"""Use a dedicated SQLite test database regardless of the local development engine."""
from .test import *  # noqa: F401,F403

from .test import sqlite_database

DB_ENGINE = "sqlite"
DATABASES = {"default": sqlite_database(":memory:")}
