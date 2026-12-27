#!/bin/sh
# Arranque en Railway: prepara la base y lanza el servidor.
set -e
mkdir -p "${DATA_DIR:-.}/media"
python manage.py migrate --noinput
python manage.py seed_categories
# Administrador inicial (opcional): define DJANGO_SUPERUSER_USERNAME / _PASSWORD / _EMAIL y se crea una sola vez.
if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  python manage.py createsuperuser --noinput --email "${DJANGO_SUPERUSER_EMAIL:-admin@example.com}" || echo "(el administrador ya existía)"
fi
exec gunicorn config.wsgi --bind "0.0.0.0:${PORT:-8000}" --workers 2 --threads 4 --access-logfile -
