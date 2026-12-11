"""Konfiguration der DAGs aus Umgebungsvariablen (.env -> Container)."""

from __future__ import annotations

import logging
import os
from datetime import timedelta
from pathlib import Path

import pendulum

LOGGER = logging.getLogger("airflow.task")

START_DATE = pendulum.datetime(2026, 1, 1, tz="Europe/Berlin")

# Pool für speicherintensive ML-Tasks; Zuweisung über airflow_local_settings.py.
ML_POOL = "ml_heavy"

# Wurzel der Nachbar-Repos im Container (/opt/blindspot) bzw. lokal (development/Integationsprojekt).
REPOS_ROOT = Path(os.getenv("BLINDSPOT_REPOS_ROOT", Path(__file__).resolve().parents[3]))
CONFIG_DIR = Path(os.getenv("BLINDSPOT_CONFIG_DIR", Path(__file__).resolve().parents[2] / "config"))


def schedule_from_env(name: str, default: str | None = None):
    """Leer/`none`/`manual` = nur manuell; sonst Cron-Ausdruck oder Preset (`@daily`)."""
    value = os.getenv(name, default or "").strip()
    if not value or value.lower() in {"none", "manual"}:
        return None
    return value


def log_failure(context) -> None:
    ti = context.get("task_instance")
    LOGGER.error(
        "Task fehlgeschlagen: dag=%s task=%s run=%s try=%s",
        getattr(ti, "dag_id", "?"),
        getattr(ti, "task_id", "?"),
        context.get("run_id"),
        getattr(ti, "try_number", "?"),
    )


DEFAULT_ARGS = {
    "owner": "blindspot",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "on_failure_callback": log_failure,
}


def heise_on_path() -> None:
    """Heise-Code ist kein Paket (`src.*`); Repo-Ordner in sys.path aufnehmen."""
    import sys

    heise_dir = str(REPOS_ROOT / os.getenv("HEISE_REPO_DIR", "fhdw-ip-heise-import-refactoring"))
    if heise_dir not in sys.path:
        sys.path.insert(0, heise_dir)
