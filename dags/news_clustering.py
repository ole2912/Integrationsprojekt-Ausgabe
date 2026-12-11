"""news_clustering (Owner: Heise-Gruppe) – Event-/Topic-Clustering, Blindspots, Retention.

Schedule über NEWS_CLUSTERING_SCHEDULE: leer = manuell, Cron/Preset (z. B. `@daily`)
oder `asset` = nach jedem erfolgreichen news_ingestion-Lauf.
"""

from __future__ import annotations

import os
from datetime import timedelta

from airflow.sdk import dag, task

from blindspot_common.assets import ARTICLES_READY
from blindspot_common.config import DEFAULT_ARGS, LOGGER, START_DATE, heise_on_path, schedule_from_env


def _schedule():
    if os.getenv("NEWS_CLUSTERING_SCHEDULE", "").strip().lower() == "asset":
        return [ARTICLES_READY]
    return schedule_from_env("NEWS_CLUSTERING_SCHEDULE")


@dag(
    dag_id="news_clustering",
    schedule=_schedule(),
    start_date=START_DATE,
    catchup=False,
    max_active_runs=1,
    default_args={**DEFAULT_ARGS, "retries": 1},
    tags=["team:heise", "news", "clustering", "blindspots"],
    doc_md=__doc__,
)
def news_clustering():
    @task
    def fetch_analysis_window() -> dict:
        heise_on_path()
        from src.analysis.pipeline import fetch_window_data

        return fetch_window_data()

    # Pool ml_heavy via airflow_local_settings.task_policy
    @task(execution_timeout=timedelta(hours=2))
    def cluster_analyze_store(payload: dict) -> dict:
        heise_on_path()
        from src.analysis.pipeline import run_analysis

        return run_analysis(payload)

    @task(trigger_rule="all_done")
    def cleanup_history() -> dict[str, int]:
        heise_on_path()
        from src.analysis.pipeline import cleanup_expired_data

        result = cleanup_expired_data()
        LOGGER.info("Retention-Cleanup: %s", result)
        return result

    cluster_analyze_store(fetch_analysis_window()) >> cleanup_history()


news_clustering()
