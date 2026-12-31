"""Offline build configuration. Never import production secrets or connect to a DB."""
import os

os.environ['DJANGO_DEBUG'] = 'True'
os.environ.pop('DJANGO_SECRET_KEY', None)

from .test_settings import *  # noqa: E402,F403
from . import base_settings as base  # noqa: E402

STORAGES = {
    **base.STORAGES,
    'staticfiles': base.COMPRESSED_STATIC_STORAGE,
}
