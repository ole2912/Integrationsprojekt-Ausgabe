"""sentiment_scoring (Owner: Sentiment-Gruppe) – hybride Sentimentanalyse der
Reddit-Posts/-Kommentare (`hybrid_sentiment_analysis.run_pipeline`).

Wird durch das Asset `reddit/comments` ausgelöst.
SENTIMENT_MODE=local (Default, kostenlos): Jev-Ersatz `services/jev_local.py` und
LLM-Eskalation über Ollama nativ auf dem Host. `real`: echtes Jev über OpenRouter
(kostenpflichtig). `stub`: Fake für Jev und Ollama (nur Entwicklung/CI).
Die Jev-Kosten des Laufs werden aus `sentiment.*_Sentiment.metrics->>'cost_usd'`
summiert und im Log sowie im XCom (`jev_cost_usd`) ausgewiesen.
"""

from __future__ import annotations

import dataclasses
import os
from datetime import timedelta

from airflow.sdk import dag, task

from blindspot_common.assets import REDDIT_COMMENTS, SENTIMENT_SCORES
from blindspot_common.config import CONFIG_DIR, DEFAULT_ARGS, LOGGER, START_DATE

SENTIMENT_MODES = {"local", "stub", "real"}
JEV_COST_SQL = """
SELECT count(*) AS calls, coalesce(sum((metrics->>'cost_usd')::numeric), 0) AS usd
FROM (
    SELECT metrics FROM {schema}."Post_Sentiment" WHERE provider_name = 'jev' AND run_id = :run_id
    UNION ALL
    SELECT metrics FROM {schema}."Comment_Sentiment" WHERE provider_name = 'jev' AND run_id = :run_id
) AS jev
"""


def jev_cost_for_run(database_url: str, schema: str, run_id: str) -> dict:
    """Neue Jev-Aufrufe eines Laufs und deren Kosten in USD (wiederverwendete kosten nichts)."""
    from sqlalchemy import create_engine, text

    engine = create_engine(database_url)
    try:
        with engine.connect() as conn:
            row = conn.execute(text(JEV_COST_SQL.format(schema=schema)), {"run_id": run_id}).one()
    finally:
        engine.dispose()
    return {"jev_calls": int(row.calls), "jev_cost_usd": float(row.usd)}


@dag(
    dag_id="sentiment_scoring",
    schedule=[REDDIT_COMMENTS],
    start_date=START_DATE,
    catchup=False,
    max_active_runs=1,
    default_args={**DEFAULT_ARGS, "retries": 1},
    tags=["team:sentiment", "sentiment", "reddit"],
    doc_md=__doc__,
)
def sentiment_scoring():
    # Pool ml_heavy via airflow_local_settings.task_policy
    @task(outlets=[SENTIMENT_SCORES], execution_timeout=timedelta(hours=3))
    def sentiment_run() -> dict:
        mode = os.getenv("SENTIMENT_MODE", "local").strip().lower()
        if mode not in SENTIMENT_MODES:
            raise ValueError(f"SENTIMENT_MODE muss local, stub oder real sein, nicht {mode!r}")
        os.environ.setdefault("HYBRID_SENTIMENT_CONFIG", str(CONFIG_DIR / f"sentiment.{mode}.toml"))
        if mode == "stub":
            os.environ.setdefault("OPENROUTER_API_KEY", "stub-key-not-billed")
        elif mode == "local":
            os.environ.setdefault("JEV_LOCAL_API_KEY", "local-not-billed")
        LOGGER.info("Sentiment-Modus %s, Config %s", mode, os.environ["HYBRID_SENTIMENT_CONFIG"])

        from airflow.sdk.exceptions import AirflowFailException
        from hybrid_sentiment_analysis import ConfigurationError, run_pipeline

        try:
            summary = run_pipeline()
        except ConfigurationError as exc:
            # Fehlender API-Key / Ollama-Modell: ein Retry ändert nichts.
            raise AirflowFailException(f"Sentiment-Konfiguration ({mode}): {exc}") from exc
        result = dataclasses.asdict(summary)
        try:
            result |= jev_cost_for_run(
                os.environ["HYBRID_SENTIMENT_DATABASE_URL"],
                os.getenv("HYBRID_SENTIMENT_TARGET_SCHEMA", "sentiment"),
                summary.run_id,
            )
            LOGGER.info("Jev-Kosten dieses Laufs: %d Aufrufe, %.6f USD", result["jev_calls"], result["jev_cost_usd"])
        except Exception:
            LOGGER.warning("Jev-Kosten konnten nicht ermittelt werden", exc_info=True)
        LOGGER.info("Sentiment-Lauf: %s", result)
        return result

    sentiment_run()


sentiment_scoring()
