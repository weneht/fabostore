#!/bin/sh
# Entrypoint DEV: czeka na bazę, synchronizuje venv (volume), migruje.
set -e

if [ "$DATABASE" = "postgres" ]; then
  echo "Czekam na PostgreSQL..."
  while ! nc -z "$SQL_HOST" "$SQL_PORT"; do sleep 0.2; done
fi

# venv jest w named volume — po zmianie uv.lock trzeba go odświeżyć
(cd /usr/src && uv sync --frozen --project /usr/src >/dev/null)

if [ "$RUN_MIGRATIONS" = "1" ]; then
  python manage.py migrate --noinput
  python manage.py compilemessages --ignore=.venv >/dev/null 2>&1 || true
fi

exec "$@"
