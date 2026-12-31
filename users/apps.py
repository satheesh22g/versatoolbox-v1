

from django.apps import AppConfig
import logging

from .oauth_logging import RedactOAuthQuery

oauth_query_filter = RedactOAuthQuery()

class UsersConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'users'

    def ready(self):
        for name in ("django.request", "django.server"):
            logging.getLogger(name).addFilter(oauth_query_filter)
