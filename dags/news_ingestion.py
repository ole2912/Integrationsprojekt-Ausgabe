"""news_ingestion (Owner: Heise-Gruppe) – RSS-Abruf, Scraping, Embeddings.

Ruft ausschließlich die öffentlichen Funktionen des Heise-Repos auf; die Original-DAG
`article_ingestion` wird nicht geladen (keine Doppelausführung).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from airflow.sdk import dag, get_current_context, task

from blindspot_common.assets import ARTICLES_READY
from blindspot_common.config import DEFAULT_ARGS, LOGGER, START_DATE, heise_on_path, schedule_from_env

SCRAPE_KEYS = (
    "selected", "success", "partial_success", "consent_required", "paywall", "robots_denied",
    "no_content", "http_error", "unsupported_content_type", "rate_limited", "skipped",
    "temporary_error", "permanent_error", "domain_aborted",
)


def _run_id() -> str:
    context = get_current_context()
    return context.get("run_id") or "manual_unknown"


@dag(
    dag_id="news_ingestion",
    schedule=schedule_from_env("NEWS_INGESTION_SCHEDULE"),
    start_date=START_DATE,
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    tags=["team:heise", "news", "rss", "embeddings"],
    doc_md=__doc__,
)
def news_ingestion():
    @task
    def load_and_sync_feeds() -> list[dict[str, Any]]:
        heise_on_path()
        from src.rss_pipeline.pipeline import (
            get_active_feeds,
            load_configured_feeds,
            sync_feed_definitions,
        )

        feeds = load_configured_feeds()
        LOGGER.info("Feed-Sync: %s", sync_feed_definitions(feeds))
        return get_active_feeds()

    @task(retries=1, retry_delay=timedelta(minutes=1))
    def process_feed(feed: dict[str, Any]) -> dict[str, Any]:
        heise_on_path()
        from src.rss_pipeline.pipeline import process_feed as heise_process_feed

        return heise_process_feed(feed, dag_run_id=_run_id())

    @task(trigger_rule="none_failed")
    def candidate_batches(results: list[dict[str, Any]]) -> list[list[int]]:
        heise_on_path()
        from src.rss_pipeline.scraping.pipeline import select_article_batches

        statuses = [item.get("status") for item in results]
        LOGGER.info(
            "RSS: feeds=%d ok=%d failed=%d inserted=%d",
            len(results),
            statuses.count("ok"),
            sum(s not in {"ok", "not_modified"} for s in statuses),
            sum(int(item.get("inserted") or 0) for item in results),
        )
        return select_article_batches()

    @task(max_active_tis_per_dag=8, execution_timeout=timedelta(minutes=15))
    def scrape_batch(article_ids: list[int]) -> dict[str, int]:
        heise_on_path()
        from src.rss_pipeline.scraping.pipeline import process_article_batch

        return process_article_batch(article_ids, dag_run_id=_run_id())

    @task(trigger_rule="none_failed")
    def summarize_scraping(results: list[dict[str, int]]) -> dict[str, int]:
        summary = {key: sum(int(r.get(key, 0)) for r in results) for key in SCRAPE_KEYS}
        LOGGER.info("Scraping: %s", summary)
        return summary

    # Pool ml_heavy via airflow_local_settings.task_policy
    @task(outlets=[ARTICLES_READY], execution_timeout=timedelta(hours=2))
    def embed_articles(_scraping: dict[str, int]) -> dict[str, int]:
        heise_on_path()
        from src.embeddings.pipeline import embed_analysis_candidates

        return embed_analysis_candidates()

    feeds = load_and_sync_feeds()
    batches = candidate_batches(process_feed.expand(feed=feeds))
    embed_articles(summarize_scraping(scrape_batch.expand(article_ids=batches)))


news_ingestion()
