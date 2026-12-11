#!/usr/bin/env bash
# Idempotente Anwendungs-Initialisierung (läuft als Benutzer blindspot).
set -euo pipefail
REPOS="${BLINDSPOT_REPOS_ROOT}"

echo "[init-app] Heise-Migrationen (Schema aktualitaet)"
(cd "${REPOS}/fhdw-ip-heise-import-refactoring" && PYTHONPATH=. python -m src.database_connector.init_db | tail -n 1)

echo "[init-app] Reddit-Schema"
python "${REPOS}/reddit-integrationsprojekt-master/scripts/init_database.py"

echo "[init-app] Integrationsergänzungen (docker/sql)"
for f in "${BLINDSPOT_HOME}"/docker/sql/*.sql; do
  PGPASSWORD="${APP_DB_PASSWORD}" psql -v ON_ERROR_STOP=1 -q -h 127.0.0.1 -U app -d blindspot -f "$f"
done

echo "[init-app] Airflow-Metadaten-DB"
airflow db migrate >/dev/null
airflow pools set ml_heavy 1 "Speicherintensive ML-Tasks (Embedding, Clustering, Sentiment) nie parallel" >/dev/null

if [[ ! -s "${AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE}" ]]; then
  python -c 'import json, sys; print(json.dumps({sys.argv[1]: sys.argv[2]}))' \
    "${AIRFLOW_ADMIN_USERNAME}" "${AIRFLOW_ADMIN_PASSWORD}" > "${AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE}"
fi
echo "[init-app] fertig"
