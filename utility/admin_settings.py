"""Use explicitly for authorized database administration."""
from .base_settings import *  # noqa: F403
from .base_settings import _database

DATABASES = {"default": _database("VERSATOOLBOX_DATABASE_DIRECT_URL")}
