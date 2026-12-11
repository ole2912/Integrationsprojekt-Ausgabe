"""Importiert die Beispielsammlung der Reddit-Gruppe (`reddit_heise.db`, SQLite) in Schema `reddit`.

Für Demos, wenn Reddit das Sammeln blockiert. Der Code der Gruppe bleibt unverändert; das
SQLite-Schema ist ein älterer Stand und wird hier so abgebildet, wie es die Migrationen der
Gruppe tun (`sql/01_migrate_existing_matches.sql`,
`paper/sql/reddit_heise_comment_parent_id_without_prefix_postgres.sql`):
- reddit_posts: veraltete Spalten article_id/matching_score/matching_method entfallen
- reddit_comments: parent_reddit_id_without_prefix und parent_comment_id werden abgeleitet
- reddit_post_article_matches: reddit_post_id -> post_id, source_article_id -> article_id,
  evidence_source/evidence_url/last_seen_at wie in der Migration

Bricht ab, wenn das Schema `reddit` schon Posts enthält (außer mit --replace).
"""

from __future__ import annotations

import argparse
import os
import sqlite3
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SQLITE = ROOT.parent / "reddit-integrationsprojekt-master" / "reddit_heise.db"
# Im Container aus docker/env.sh (DB_URL_APP), sonst Host-Port aus docker-compose.yml
DEFAULT_DSN = os.environ.get("DB_URL_APP", "postgresql://app:blindspot@127.0.0.1:15432/blindspot").replace(
    "postgresql+psycopg://", "postgresql://"
)

BOOLEAN_COLUMNS = {"controversiality", "url_match", "is_active"}
# Reihenfolge = Fremdschlüssel-Reihenfolge
TABLES = [
    ("sources", {}),
    ("subreddits", {}),
    ("reddit_local_article", {}),
    ("reddit_posts", {}),
    ("reddit_comments", {}),
    ("reddit_post_interactions", {}),
    ("reddit_comment_interactions", {}),
    ("reddit_post_article_matches", {"reddit_post_id": "post_id", "source_article_id": "article_id"}),
]

POST_IMPORT_SQL = [
    """UPDATE reddit.reddit_comments
       SET parent_reddit_id_without_prefix = regexp_replace(parent_reddit_id, '^t[0-9]_', '')
       WHERE parent_reddit_id IS NOT NULL AND parent_reddit_id_without_prefix IS NULL""",
    """UPDATE reddit.reddit_comments AS child SET parent_comment_id = parent.id
       FROM reddit.reddit_comments AS parent
       WHERE child.parent_reddit_id ~ '^t1_'
         AND child.parent_reddit_id_without_prefix = parent.reddit_id
         AND child.post_id = parent.post_id AND child.parent_comment_id IS NULL""",
    """UPDATE reddit.reddit_post_article_matches SET evidence_source = 'POST_TITLE'
       WHERE match_method = 'SEMANTIC_TITLE' AND evidence_source = 'POST_TARGET'""",
    """UPDATE reddit.reddit_post_article_matches m SET evidence_url = p.target_url
       FROM reddit.reddit_posts p
       WHERE p.id = m.post_id AND m.evidence_url IS NULL AND m.match_method IN ('EXACT_URL', 'HEISE_ID')""",
    """UPDATE reddit.reddit_post_article_matches SET last_seen_at = matched_at WHERE last_seen_at IS NULL""",
]


def target_columns(pg: psycopg.Connection, table: str) -> set[str]:
    rows = pg.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'reddit' AND table_name = %s",
        (table,),
    ).fetchall()
    return {row[0] for row in rows}


def copy_table(src: sqlite3.Connection, pg: psycopg.Connection, table: str, renames: dict[str, str]) -> int:
    source_columns = [row[1] for row in src.execute(f"PRAGMA table_info({table})")]
    available = target_columns(pg, table)
    pairs = [(col, renames.get(col, col)) for col in source_columns if renames.get(col, col) in available]
    select = ", ".join(f'"{source}"' for source, _ in pairs)
    targets = [target for _, target in pairs]
    bool_idx = [i for i, name in enumerate(targets) if name in BOOLEAN_COLUMNS]
    count = 0
    with pg.cursor() as cur, cur.copy(
        f"COPY reddit.{table} ({', '.join(targets)}) FROM STDIN"
    ) as copy:
        for row in src.execute(f"SELECT {select} FROM {table} ORDER BY id"):
            values = list(row)
            for i in bool_idx:
                if values[i] is not None:
                    values[i] = bool(values[i])
            copy.write_row(values)
            count += 1
    pg.execute(
        f"SELECT setval(pg_get_serial_sequence('reddit.{table}', 'id'), "
        f"(SELECT coalesce(max(id), 1) FROM reddit.{table}))"
    )
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument("--dsn", default=DEFAULT_DSN)
    parser.add_argument("--replace", action="store_true", help="vorhandene reddit-Daten vorher löschen")
    args = parser.parse_args()
    if not args.sqlite.is_file():
        raise SystemExit(f"SQLite-Datei nicht gefunden: {args.sqlite}")

    src = sqlite3.connect(f"file:{args.sqlite}?mode=ro", uri=True)
    with psycopg.connect(args.dsn) as pg:
        existing = pg.execute("SELECT count(*) FROM reddit.reddit_posts").fetchone()[0]
        if existing and not args.replace:
            raise SystemExit(f"reddit.reddit_posts enthält bereits {existing} Zeilen – Abbruch (--replace zum Ersetzen).")
        if args.replace:
            names = ", ".join(f"reddit.{table}" for table, _ in TABLES)
            pg.execute(f"TRUNCATE {names}, reddit.reddit_post_article_match_review CASCADE")
        for table, renames in TABLES:
            print(f"{table}: {copy_table(src, pg, table, renames)}")
        for statement in POST_IMPORT_SQL:
            pg.execute(statement)
    print("Import abgeschlossen.")


if __name__ == "__main__":
    main()
