import importlib

import pytest

from conftest import ROOT

EXPECTED = {
    "news_ingestion": {"load_and_sync_feeds", "process_feed", "candidate_batches", "scrape_batch",
                       "summarize_scraping", "embed_articles"},
    "news_clustering": {"fetch_analysis_window", "cluster_analyze_store", "cleanup_history"},
    "reddit_ingestion": {"run_reddit_collection"},
    "sentiment_scoring": {"sentiment_run"},
    "reddit_collection_progress": {"start_collection", "setup", "update_posts", "search_new_posts",
                                   "save_new_posts", "mapping"},
}


@pytest.fixture(scope="module")
def dagbag():
    from airflow.dag_processing.dagbag import DagBag

    return DagBag(str(ROOT / "dags"))


def test_no_import_errors(dagbag):
    assert dagbag.import_errors == {}


def test_expected_dags_and_tasks(dagbag):
    assert set(dagbag.dag_ids) == set(EXPECTED)
    for dag_id, tasks in EXPECTED.items():
        assert set(dagbag.dags[dag_id].task_ids) == tasks, dag_id


def test_team_dags_never_overlap(dagbag):
    for dag_id in EXPECTED:
        assert dagbag.dags[dag_id].max_active_runs == 1, dag_id


def test_asset_chain(dagbag):
    ingestion = dagbag.dags["news_ingestion"].get_task("embed_articles")
    reddit = dagbag.dags["reddit_ingestion"].get_task("run_reddit_collection")
    assert [a.uri for a in ingestion.outlets] == ["blindspot://aktualitaet/articles-ready"]
    assert [a.uri for a in reddit.outlets] == ["blindspot://reddit/comments"]
    sentiment = dagbag.dags["sentiment_scoring"]
    assert "blindspot://reddit/comments" in str(sentiment.timetable.asset_condition)


def test_ml_tasks_share_single_pool(dagbag):
    policy = importlib.import_module("airflow_local_settings")
    for dag_id, task_id in policy.ML_TASKS:
        task = dagbag.dags[dag_id].get_task(task_id)
        policy.task_policy(task)
        assert task.pool == "ml_heavy"


@pytest.mark.parametrize("value,expected", [("", None), ("manual", None), ("@daily", "@daily"),
                                            ("*/30 * * * *", "*/30 * * * *")])
def test_schedule_from_env(monkeypatch, value, expected):
    import sys

    sys.path.insert(0, str(ROOT / "dags"))
    from blindspot_common.config import schedule_from_env

    monkeypatch.setenv("X_SCHEDULE", value)
    assert schedule_from_env("X_SCHEDULE") == expected


def test_clustering_asset_schedule(monkeypatch):
    from airflow.dag_processing.dagbag import DagBag

    monkeypatch.setenv("NEWS_CLUSTERING_SCHEDULE", "asset")
    bag = DagBag(str(ROOT / "dags" / "news_clustering.py"))
    assert "articles-ready" in str(bag.dags["news_clustering"].timetable.asset_condition)
