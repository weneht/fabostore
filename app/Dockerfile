# Obraz DEV (docker-compose.yml) — kod podpięty bind-mountem
FROM python:3.13-slim-trixie

WORKDIR /usr/src/app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/usr/src/app/.venv \
    UV_LINK_MODE=copy

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates netcat-openbsd gettext \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY pyproject.toml uv.lock /usr/src/
RUN cd /usr/src && uv sync --frozen --project /usr/src
ENV PATH="/usr/src/app/.venv/bin:$PATH"

COPY app/ .

ENTRYPOINT ["/bin/sh", "/usr/src/app/entrypoint.sh"]
