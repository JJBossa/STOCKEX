"""
WSGI config for control_stock project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'control_stock.settings')

if not os.environ.get("STOCKEX_WEB_BOOT_ID"):
    raise RuntimeError(
        "Inicia STOCKEX con python -m control_stock.arranque_web o manage.py runserver."
    )

application = get_wsgi_application()
