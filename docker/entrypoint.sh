#!/usr/bin/env bash
# PID 1 ist tini. Bereitet Volumes vor, initialisiert DB/Airflow idempotent und
# startet anschließend supervisord (oder ein beliebiges anderes Kommando).
set -euo pipefail

source "${BLINDSPOT_HOME}/docker/env.sh"

mkdir -p "${DATA_DIR}"/{pgdata,hf-cache,logs/airflow,logs/reddit/diagnostics,reddit/chrome-profile}
chown postgres:postgres "${DATA_DIR}/pgdata" && chmod 700 "${DATA_DIR}/pgdata"
chown -R blindspot:blindspot "${DATA_DIR}/hf-cache" "${DATA_DIR}/logs" "${DATA_DIR}/reddit"
# Xvfb-Lock eines hart beendeten Containers entfernen
rm -f /tmp/.X99-lock
install -d -o postgres -g postgres -m 2775 /var/run/postgresql

if [[ "${1:-}" == "supervisord" && "${SKIP_INIT:-false}" != "true" ]]; then
  "${BLINDSPOT_HOME}/docker/init-postgres.sh"
  setpriv --reuid=blindspot --regid=blindspot --init-groups \
    env HOME=/home/blindspot "${BLINDSPOT_HOME}/docker/init-app.sh"
  runuser -u postgres -- pg_ctl -D "${PGDATA}" -m fast -w stop >/dev/null
fi

exec "$@"
