#!/usr/bin/env bash
# Legt (einmalig) den Cluster an und stellt Rollen, Datenbanken und Schemas
# idempotent her. Lässt PostgreSQL für init-app.sh laufen.
set -euo pipefail

as_pg() { runuser -u postgres -- env PGHOST=/var/run/postgresql "$@"; }

if [[ ! -s "${PGDATA}/PG_VERSION" ]]; then
  echo "[init-postgres] initdb in ${PGDATA}"
  as_pg initdb -D "${PGDATA}" --encoding=UTF8 --locale=C.UTF-8 --auth-local=peer --auth-host=scram-sha-256 >/dev/null
  cat >> "${PGDATA}/postgresql.conf" <<CONF
listen_addresses = '*'
shared_buffers = 256MB
max_connections = 200
timezone = 'Europe/Berlin'
CONF
  echo "host all all 0.0.0.0/0 scram-sha-256" >> "${PGDATA}/pg_hba.conf"
fi

as_pg pg_ctl -D "${PGDATA}" -o "-c listen_addresses=127.0.0.1" -w start >/dev/null

as_pg psql -v ON_ERROR_STOP=1 -q -d postgres \
  -v app_pw="${APP_DB_PASSWORD}" -v airflow_pw="${AIRFLOW_DB_PASSWORD}" -v dash_pw="${DASHBOARD_DB_PASSWORD}" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN', r) FROM unnest(ARRAY['app','airflow','dashboard_ro']) r
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) \gexec
ALTER ROLE app PASSWORD :'app_pw';
ALTER ROLE airflow PASSWORD :'airflow_pw';
ALTER ROLE dashboard_ro PASSWORD :'dash_pw';
SELECT 'CREATE DATABASE airflow OWNER airflow' WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname='airflow') \gexec
SELECT 'CREATE DATABASE blindspot OWNER app' WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname='blindspot') \gexec
SQL

as_pg psql -v ON_ERROR_STOP=1 -q -d blindspot <<'SQL'
CREATE SCHEMA IF NOT EXISTS aktualitaet AUTHORIZATION app;
CREATE SCHEMA IF NOT EXISTS reddit AUTHORIZATION app;
CREATE SCHEMA IF NOT EXISTS sentiment AUTHORIZATION app;
-- pgvector muss im Heise-Schema liegen (die Heise-Migrationen prüfen das); nie in public.
CREATE EXTENSION IF NOT EXISTS vector SCHEMA aktualitaet;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
-- D2: Dashboard liest nur.
GRANT CONNECT ON DATABASE blindspot TO dashboard_ro;
GRANT USAGE ON SCHEMA aktualitaet, reddit, sentiment TO dashboard_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA aktualitaet, reddit, sentiment TO dashboard_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE app IN SCHEMA aktualitaet, reddit, sentiment GRANT SELECT ON TABLES TO dashboard_ro;
SQL
echo "[init-postgres] Rollen, Datenbanken und Schemas bereit"
