"""Explicit SQLite profile for local demos."""
import os

from .base_settings import *  # noqa: F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3",
                         "NAME": os.environ["VERSATOOLBOX_SQLITE_PATH"]}}
