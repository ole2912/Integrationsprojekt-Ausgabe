-- Integrationsergänzung (Change Request an Reddit-/Dashboard-Gruppe, siehe docs/decision-log.md):
-- Das Dashboard liest manuelle Bewertungen von Reddit-Artikel-Zuordnungen, die Tabelle
-- wird aber von keinem Gruppen-Repo angelegt. Leer angelegt -> LEFT JOIN liefert NULL.
CREATE TABLE IF NOT EXISTS reddit.reddit_post_article_match_review (
    match_id     integer PRIMARY KEY
                 REFERENCES reddit.reddit_post_article_matches (id) ON DELETE CASCADE,
    review_label text NOT NULL,
    reviewed_at  timestamptz NOT NULL DEFAULT now(),
    reviewer     text
);
