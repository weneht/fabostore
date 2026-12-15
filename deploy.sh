#!/bin/bash
# Deploy na VPS (wzór z fabo): pull, przebudowa obrazów, migracje w entrypoincie.
# Pierwsze wdrożenie: najpierw deploy/install.sh (użytkownik, katalogi, sieć, zapora, kopia) — docs/WDROZENIE_API.md.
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

# Użytkownik systemowy fabostore (zakłada go deploy/install.sh) — właściciel plików w kontenerach
if ! id fabostore >/dev/null 2>&1; then
  echo "Brak użytkownika 'fabostore' — uruchom najpierw: sudo deploy/install.sh" >&2
  exit 1
fi
export FABOSTORE_UID="$(id -u fabostore)" FABOSTORE_GID="$(id -g fabostore)"
export FABOSTORE_ENV_FILE="${FABOSTORE_ENV_FILE:-/etc/fabostore/fabostore.env}"
if [[ ! -r "$FABOSTORE_ENV_FILE" ]]; then
  echo "Brak pliku ze zmiennymi: $FABOSTORE_ENV_FILE (docs/WDROZENIE_API.md, krok 4)" >&2
  exit 1
fi

mkdir -p logs/app logs/celery logs/celerybeat
sudo chown -R "$FABOSTORE_UID:$FABOSTORE_GID" logs/

# app, celery i celerybeat dzielą jeden obraz (fabostore-app) — budujemy go raz;
# równoległy build trzech serwisów kończy się błędem „image already exists” (containerd).
$COMPOSE build app
$COMPOSE up -d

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

echo "Deploy zakończony."
