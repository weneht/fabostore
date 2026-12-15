#!/bin/sh
# Zapora kontenerów fabostore (sieć Dockera "fabostore" 172.30.92.0/24) — wzór: portal-fw.sh.
# Kontenery mogą: rozmawiać ze sobą (app, celery, db, redis), odpowiadać Caddy, łączyć się z internetem
# (SMTP kei.pl, DNS). Nie mogą: tailnetu, sieci prywatnych (w tym portalu i wędzarni) ani nowych
# połączeń do usług tego serwera. Zapór portalu i wędzarni nie rusza.
# Uwaga: portal-fw.sh odcina całe 172.16.0.0/12 — tu najpierw przepuszczamy własną podsieć.
N=172.30.92.0/24
for c in DOCKER-USER INPUT; do iptables -N $c 2>/dev/null; done
while iptables -D DOCKER-USER -s $N -j FABOSTORE-OUT 2>/dev/null; do :; done
while iptables -D INPUT -s $N -m conntrack --ctstate NEW -j DROP 2>/dev/null; do :; done
iptables -F FABOSTORE-OUT 2>/dev/null || iptables -N FABOSTORE-OUT
iptables -A FABOSTORE-OUT -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
iptables -A FABOSTORE-OUT -d $N -j RETURN
for d in 100.64.0.0/10 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16; do iptables -A FABOSTORE-OUT -d $d -j DROP; done
iptables -A FABOSTORE-OUT -j RETURN
iptables -I DOCKER-USER 1 -s $N -j FABOSTORE-OUT
iptables -I INPUT 1 -s $N -m conntrack --ctstate NEW -j DROP
echo "zapora fabostore: OK"
