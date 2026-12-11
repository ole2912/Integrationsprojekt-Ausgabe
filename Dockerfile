# syntax=docker/dockerfile:1.7
# Blindspot Monitor – C1: ein Container mit PostgreSQL 16 + pgvector, Airflow 3.4,
# Reddit-Collector-Dienst, Sentiment-Stub und Dashboard (FastAPI, read-only); Prozesse via supervisord/tini.
#
# Die Gruppen-Repos werden als benannte Build-Kontexte eingebunden (docker-compose.yml:
# additional_contexts) und im Image im selben Nachbar-Layout abgelegt wie lokal, damit
# die relativen Pfadquellen in pyproject.toml/uv.lock gültig bleiben.

ARG PYTHON_IMAGE=python:3.13-slim-bookworm
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.7

FROM ${UV_IMAGE} AS uv

# ---------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS builder
COPY --from=uv /uv /usr/local/bin/uv
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential git \
    && rm -rf /var/lib/apt/lists/*
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python3.13

COPY --from=reddit . /opt/blindspot/reddit-integrationsprojekt-master
COPY --from=sentiment . /opt/blindspot/Master_Q3_26_IP_Sentiment-main
COPY --from=heise requirements.txt /opt/blindspot/fhdw-ip-heise-import-refactoring/requirements.txt
WORKDIR /opt/blindspot/blindspot-monitor
COPY pyproject.toml uv.lock ./
COPY scripts/check_heise_requirements.py scripts/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev \
    && /opt/venv/bin/python scripts/check_heise_requirements.py \
         /opt/blindspot/fhdw-ip-heise-import-refactoring/requirements.txt

# ---------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runtime
ENV DEBIAN_FRONTEND=noninteractive \
    TZ=Europe/Berlin \
    PYTHONUNBUFFERED=1 \
    PG_MAJOR=16

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates gnupg \
    && install -d /usr/share/postgresql-common/pgdg \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
         -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
    && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt bookworm-pgdg main" \
         > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
         postgresql-${PG_MAJOR} postgresql-${PG_MAJOR}-pgvector \
         chromium chromium-driver chromium-sandbox xvfb x11vnc xauth \
         fonts-liberation tzdata supervisor tini procps netcat-openbsd \
         libatomic1 libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 50000 blindspot \
    && useradd --uid 50000 --gid 50000 --create-home --shell /bin/bash blindspot

COPY --from=builder /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:/usr/lib/postgresql/${PG_MAJOR}/bin:$PATH \
    VIRTUAL_ENV=/opt/venv

# Playwright-Chromium für den Browser-Fallback des Heise-Scrapers (getrennt vom
# Debian-Chromium, den der Reddit-Collector per Selenium nutzt).
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
RUN playwright install --with-deps chromium \
    && chmod -R a+rX /opt/playwright \
    && rm -rf /var/lib/apt/lists/*

COPY --from=heise . /opt/blindspot/fhdw-ip-heise-import-refactoring
COPY --from=reddit . /opt/blindspot/reddit-integrationsprojekt-master
COPY --from=sentiment . /opt/blindspot/Master_Q3_26_IP_Sentiment-main
COPY --from=dashboard . /opt/blindspot/blindspot-dashboard
COPY . /opt/blindspot/blindspot-monitor

ENV AIRFLOW_HOME=/opt/airflow \
    BLINDSPOT_HOME=/opt/blindspot/blindspot-monitor \
    BLINDSPOT_REPOS_ROOT=/opt/blindspot \
    DATA_DIR=/var/lib/blindspot \
    PGDATA=/var/lib/blindspot/pgdata \
    HF_HOME=/var/lib/blindspot/hf-cache \
    SENTENCE_TRANSFORMERS_HOME=/var/lib/blindspot/hf-cache/sentence-transformers \
    DISPLAY=:99

RUN mkdir -p ${AIRFLOW_HOME}/config ${DATA_DIR} /tmp/.X11-unix \
    && chmod 1777 /tmp/.X11-unix \
    && ln -sf ${BLINDSPOT_HOME}/airflow_local_settings.py ${AIRFLOW_HOME}/config/airflow_local_settings.py \
    && chmod +x ${BLINDSPOT_HOME}/docker/*.sh \
    && chown -R blindspot:blindspot ${AIRFLOW_HOME}

WORKDIR /opt/blindspot/blindspot-monitor
EXPOSE 8080 8050 8081 5900
HEALTHCHECK --interval=30s --timeout=10s --start-period=180s --retries=5 \
    CMD curl -fsS http://localhost:8080/api/v2/monitor/health >/dev/null || exit 1
ENTRYPOINT ["/usr/bin/tini", "--", "/opt/blindspot/blindspot-monitor/docker/entrypoint.sh"]
CMD ["supervisord", "-n", "-c", "/opt/blindspot/blindspot-monitor/docker/supervisord.conf"]
