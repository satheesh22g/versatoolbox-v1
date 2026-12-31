"""
ASGI config for utility project.

It exposes the ASGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/3.2/howto/deployment/asgi/
"""

import os

from django.core.asgi import get_asgi_application
from utility.temp_files import opportunistic_cleanup

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'utility.settings')

application = get_asgi_application()
opportunistic_cleanup()
