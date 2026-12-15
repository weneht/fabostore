#!/bin/bash
# Jednorazowa instalacja fabostore na VPS (jako root: sudo deploy/install.sh). Można uruchamiać ponownie.
# Robi: użytkownik systemowy, katalogi danych, ACL dla Caddy, sieć Dockera, zaporę kontenerów, kopię nocną.
# NIE rusza: Caddyfile (dopisz ręcznie deploy/caddy/fabostore.caddy), ufw (komenda w tamtym pliku), .env (docs/WDROZENIE_API.md).
set -e
if [[ $EUID -ne 0 ]]; then echo "Uruchom jako root: sudo $0" >&2; exit 1; fi
cd "$(dirname "$0")"

DATA=/srv/www/fabostore
ENVDIR=/etc/fabostore

id fabostore >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin fabostore
FUID=$(id -u fabostore); FGID=$(id -g fabostore)

install -d -m 750 -o "$FUID" -g "$FGID" "$DATA" "$DATA/static" "$DATA/media" "$DATA/private"
# plik ze zmiennymi czyta docker compose uruchamiany przez użytkownika z grupy docker (i tak równoważnej rootowi)
install -d -m 750 -o root -g docker "$ENVDIR"

# Caddy czyta static i media oraz (tylko przez handle_response) private — ACL bez dodawania go do grupy (bez restartu Caddy)
if ! command -v setfacl >/dev/null; then apt-get install -y acl; fi
setfacl -m u:caddy:rx "$DATA" "$DATA/static" "$DATA/media" "$DATA/private"
setfacl -d -m u:caddy:rX "$DATA/static" "$DATA/media" "$DATA/private"
setfacl -R -m u:caddy:rX "$DATA/static" "$DATA/media" "$DATA/private"

docker network inspect fabostore >/dev/null 2>&1 || docker network create --subnet 172.30.92.0/24 --gateway 172.30.92.1 fabostore

install -m 755 fabostore-fw.sh /usr/local/sbin/fabostore-fw.sh
install -m 755 fabostore-kopia.sh /usr/local/sbin/fabostore-kopia.sh
install -m 644 fabostore-fw.service fabostore-kopia.service fabostore-kopia.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now fabostore-fw.service fabostore-kopia.timer

echo "OK. Użytkownik fabostore: uid=$FUID gid=$FGID. Dalej: /etc/fabostore/fabostore.env, Caddyfile, deploy.sh."
