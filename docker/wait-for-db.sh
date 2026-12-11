#!/usr/bin/env bash
# Startet das übergebene Kommando erst, wenn PostgreSQL Verbindungen annimmt.
set -euo pipefail
until pg_isready -q -h 127.0.0.1 -p 5432; do sleep 1; done
exec "$@"
