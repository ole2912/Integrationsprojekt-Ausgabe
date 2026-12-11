"""Airflow-Cluster-Policy des Blindspot Monitors.

Weist speicherintensive ML-Tasks dem Pool `ml_heavy` (1 Slot) zu, damit nie zwei
Modelle gleichzeitig im Arbeitsspeicher liegen (Ersatz für die strikte Sequenz aus O1,
siehe docs/decision-log.md). Liegt im Container unter $AIRFLOW_HOME/config/.
"""

ML_POOL = "ml_heavy"
ML_TASKS = {
    ("news_ingestion", "embed_articles"),
    ("news_clustering", "cluster_analyze_store"),
    ("sentiment_scoring", "sentiment_run"),
}


def task_policy(task) -> None:
    if (task.dag_id, task.task_id) in ML_TASKS:
        task.pool = ML_POOL
