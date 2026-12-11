#!/usr/bin/env bash
# Für `docker compose exec`: Laufzeit-Umgebung laden und Kommando ausführen.
set -euo pipefail
source "${BLINDSPOT_HOME}/docker/env.sh"
exec "$@"
