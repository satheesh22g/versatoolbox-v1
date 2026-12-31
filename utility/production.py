"""Fail closed if a production worker is started with unsafe settings."""
from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F403
from . import settings as base

if base.DATABASES['default']['USER'] != 'versatoolbox_app':
    raise ImproperlyConfigured('Production requires the restricted versatoolbox_app database role.')
if base.DEBUG:
    raise ImproperlyConfigured('Production requires DJANGO_DEBUG=False.')
if not (base.SECURE_SSL_REDIRECT and base.SESSION_COOKIE_SECURE and base.CSRF_COOKIE_SECURE):
    raise ImproperlyConfigured('Production requires HTTPS redirection and secure cookies.')
if not (base.GOOGLE_ONLY_SIGN_IN and base.GOOGLE_OAUTH_ENABLED):
    raise ImproperlyConfigured('Production requires configured Google-only sign-in.')
if base.SECURE_HSTS_SECONDS <= 0:
    raise ImproperlyConfigured('Production requires a positive DJANGO_SECURE_HSTS_SECONDS.')
if base._env_bool('RENDER', False) and not base._env_bool('DJANGO_TRUST_X_FORWARDED_PROTO', False):
    raise ImproperlyConfigured('Render production requires its HTTPS proxy header.')

SECURE_REDIRECT_EXEMPT = [r'^healthz/$']
STORAGES = {
    **base.STORAGES,
    'staticfiles': base.COMPRESSED_STATIC_STORAGE,
}
# Render Free has no persistent filesystem. Staff text reports remain available.
REPORT_ATTACHMENTS_ENABLED = False
GOOGLE_PLACES_ENABLED = False

# Request and security log messages can contain paths, headers or user input.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {'private_request': {'()': 'utility.request_logging.PrivateRequestFormatter'}},
    'handlers': {
        'private_request': {
            'class': 'logging.StreamHandler',
            'formatter': 'private_request',
        },
    },
    'loggers': {
        name: {'handlers': ['private_request'], 'level': 'INFO', 'propagate': False}
        for name in ('django.request', 'django.security', 'django.server')
    },
}
