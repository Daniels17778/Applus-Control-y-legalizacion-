"""Migraciones de PostgreSQL por la conexión directa de Neon.

Uso: python manage.py migrate --settings=config.migration_settings
"""

from copy import deepcopy
import os

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F403


direct_url = os.getenv("DATABASE_URL_UNPOOLED", "").strip()
if not direct_url:
    raise ImproperlyConfigured(
        "Falta DATABASE_URL_UNPOOLED. Ejecuta neon env pull o configura "
        "la conexión directa de Neon antes de aplicar las migraciones."
    )

direct_database = dj_database_url.parse(
    direct_url, conn_max_age=0, conn_health_checks=True
)
if direct_database["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured("DATABASE_URL_UNPOOLED debe apuntar a PostgreSQL.")
if "-pooler." in direct_database.get("HOST", ""):
    raise ImproperlyConfigured(
        "DATABASE_URL_UNPOOLED debe usar el host directo, sin -pooler."
    )

direct_database.setdefault("OPTIONS", {}).setdefault("sslmode", "require")
direct_database["OPTIONS"].setdefault("connect_timeout", 15)
DATABASES = deepcopy(DATABASES)  # noqa: F405
DATABASES["default"] = direct_database
