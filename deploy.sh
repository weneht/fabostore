#!/bin/bash
# Deploy na VPS (wzór z fabo): pull, build CSS, przebudowa obrazów, migracje w entrypoincie, grupy uprawnień.
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DEPLOY_PATH="$SCRIPT_DIR/$(basename "$0")"
cd "$SCRIPT_DIR" || exit 1
COMPOSE="docker compose -f docker-compose.prod.yml"

echo "Start deployu..."

# Jeśli pull zmieni deploy.sh — uruchom nową wersję z dysku
before_hash="$(git hash-object deploy.sh 2>/dev/null || echo "")"
git pull origin main
after_hash="$(git hash-object deploy.sh 2>/dev/null || echo "")"
if [[ -n "$before_hash" && "$before_hash" != "$after_hash" ]]; then
  echo "deploy.sh zaktualizowany — ponawiam z dysku."
  exec bash "$DEPLOY_PATH" "$@"
fi

git rev-parse --short HEAD > app/.version

mkdir -p logs/app logs/celery logs/celerybeat certbot/conf certbot/www
sudo chown -R 1000:1000 logs/ || true
sudo mkdir -p /srv/www/fabostore/media /srv/www/fabostore/private
sudo chown -R 1000:1000 /srv/www/fabostore

# CSS + vendor JS przed buildem obrazu (obraz kopiuje app/theme/static)
npm ci
npm run build

$COMPOSE up -d --build

echo "Czekam na migracje..."
ready=0
for _ in $(seq 1 90); do
  if $COMPOSE exec -T app test -f /tmp/migrate.done 2>/dev/null; then ready=1; break; fi
  sleep 2
done
if [[ "$ready" -ne 1 ]]; then
  echo "Aplikacja nie zakończyła migracji." >&2
  $COMPOSE logs app --tail 80 >&2
  exit 1
fi

$COMPOSE exec -T app python manage.py setup_groups
$COMPOSE exec -T -u root app chown -R app:app /home/app/web/staticfiles

echo "Deploy zakończony."
