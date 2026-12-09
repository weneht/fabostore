#!/bin/sh
set -e

if [ "$DATABASE" = "postgres" ]; then
  echo "Czekam na PostgreSQL..."
  while ! nc -z "$SQL_HOST" "$SQL_PORT"; do sleep 0.2; done
fi

# Jedyna migracja na prod (deploy.sh czeka na /tmp/migrate.done)
python manage.py migrate --noinput
python manage.py collectstatic --noinput
touch /tmp/migrate.done

exec "$@"
