"""Asset-Verträge zwischen den Team-DAGs (O3+, siehe docs/decision-log.md)."""

from airflow.sdk import Asset

# news_ingestion -> news_clustering (optional), Reddit liest aktualitaet.article
ARTICLES_READY = Asset("blindspot://aktualitaet/articles-ready", group="news")
# reddit_ingestion -> sentiment_scoring
REDDIT_COMMENTS = Asset("blindspot://reddit/comments", group="reddit")
# sentiment_scoring -> Ausgabe/Dashboard
SENTIMENT_SCORES = Asset("blindspot://sentiment/scores", group="sentiment")
