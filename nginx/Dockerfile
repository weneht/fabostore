FROM nginx:1.29-alpine

# Szablon z ${DOMAIN} — nginx podstawia zmienne env przy starcie (envsubst).
# Plik templates/default.conf.template nadpisuje domyślny default.conf.
COPY templates/ /etc/nginx/templates/
