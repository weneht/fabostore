#!/bin/sh
set -e

if [ "$DATABASE" = "postgres" ]; then
  echo "Czekam na PostgreSQL..."
  while ! nc -z "$SQL_HOST" "$SQL_PORT"; do sleep 0.2; done
fi

exec "$@"
