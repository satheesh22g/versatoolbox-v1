"""Settings for normal application traffic over the PostgreSQL pool."""
from .base_settings import *  # noqa: F403
from .base_settings import _database, _env_bool  # noqa: F401

DATABASES = {"default": _database("VERSATOOLBOX_DATABASE_POOLED_URL")}
