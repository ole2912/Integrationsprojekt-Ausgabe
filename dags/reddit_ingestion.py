"""reddit_ingestion (Owner: Reddit-Gruppe) – startet den unveränderten Team-DAG
`reddit_collection_progress` (dags/teams/, Symlink ins Reddit-Repo), wartet auf dessen
Abschluss und meldet danach das Asset `reddit/comments` für sentiment_scoring.

Der Collector selbst läuft als eigener Dienst (Orchestrierungs-API, Port 8081) im
Container; Captchas können über VNC (Port 5900) gelöst werden.
"""

from __future__ import annotations

from datetime import timedelta

from airflow.providers.standard.operators.trigger_dagrun import TriggerDagRunOperator
from airflow.sdk import dag

from blindspot_common.assets import REDDIT_COMMENTS
from blindspot_common.config import DEFAULT_ARGS, START_DATE, schedule_from_env


@dag(
    dag_id="reddit_ingestion",
    schedule=schedule_from_env("REDDIT_INGESTION_SCHEDULE"),
    start_date=START_DATE,
    catchup=False,
    max_active_runs=1,
    default_args={**DEFAULT_ARGS, "retries": 0},
    tags=["team:reddit", "reddit"],
    doc_md=__doc__,
)
def reddit_ingestion():
    TriggerDagRunOperator(
        task_id="run_reddit_collection",
        trigger_dag_id="reddit_collection_progress",
        trigger_run_id="blindspot__{{ run_id }}",
        wait_for_completion=True,
        allowed_states=["success"],
        failed_states=["failed"],
        poke_interval=30,
        deferrable=True,
        execution_timeout=timedelta(hours=25),
        outlets=[REDDIT_COMMENTS],
    )


reddit_ingestion()
