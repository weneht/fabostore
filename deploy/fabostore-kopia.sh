#!/bin/sh
# Nocna kopia fabostore: baza (pg_dump) i pliki leadów oraz grafik katalogu. Katalog kopii tylko dla roota.
# Wzór: wedzarnia-kopia.sh. Kopia poza OVH (pull na NAS) — osobne zadanie.
set -e
D=/srv/fabostore-kopie
SRC=/srv/www/fabostore
install -d -m 700 -o root -g root "$D"
STAMP=$(date +%Y%m%d-%H%M)

F="$D/baza-$STAMP.sql.gz"
docker exec fabostore_db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$F"
gzip -t "$F"
chmod 600 "$F"

M="$D/pliki-$STAMP.tar.gz"
tar -C "$SRC" -czf "$M" media private
chmod 600 "$M"

ls -1t "$D"/baza-*.sql.gz | tail -n +15 | xargs -r rm -f    # 14 ostatnich nocy
ls -1t "$D"/pliki-*.tar.gz | tail -n +15 | xargs -r rm -f
echo "kopia: $F $M"
