# Decision Log – Blindspot Monitor (lokale Integration)

Bezug: Paper „Integrationsprojekt – Architektur & Ausgabe“. Jede Entscheidung: Kontext · Paper · neue Erkenntnis ·
Entscheidung · Konsequenzen. Status: **umgesetzt und lokal verifiziert**, sofern nicht anders vermerkt.

---

## DL-01 · Orchestrierung: O1 (ein sequenzieller DAG) → O3+ (Asset-gekoppelte Team-DAGs)

- **Paper:** O1 – ein DAG, Komponenten nacheinander, `final_check` am Ende.
- **Erkenntnis:** RSS braucht einen 30-Minuten-Takt (sonst fallen Artikel aus den Feeds → Datenverlust, QA2).
  Reddit läuft lang, ist rate-limited und kann auf ein Captcha warten (Stunden). Reddit braucht nur Artikel-URLs,
  nicht das Clustering. In O1 würde der langsamste Teil den Takt aller bestimmen.
- **Entscheidung:** Vier DAGs mit Owner je Gruppe, gekoppelt über Airflow-3-Assets:
  `news_ingestion` →(`articles-ready`)→ `news_clustering` (optional) · `reddit_ingestion` →(`reddit-comments`)→
  `sentiment_scoring`. Pro DAG `max_active_runs=1`, `catchup=False`, Retries, Failure-Callback.
  Ressourcenschutz statt Sequenz: **Pool `ml_heavy` mit 1 Slot** für `embed_articles`, `cluster_analyze_store`,
  `sentiment_run` (per Cluster-Policy, nicht im Gruppen-Code).
- **Konsequenzen:** + unabhängige Takte, Fehler isoliert je Gruppe, Asset-Graph als Gesamtüberblick.
  − kein einzelner „Pipeline-Status“; Gesamtsicht über Asset-Graph/Dashboard. Schreibende Tabellen sind disjunkt
  je DAG, daher keine Locks nötig.

## DL-02 · Trigger-Rule `all_done_min_one_success` und `final_check` entfallen

- **Paper:** Abschluss-Task mit eigener Trigger-Rule, damit Teilerfolge sichtbar bleiben.
- **Entscheidung:** Mit DL-01 hat jeder DAG seinen eigenen Status; `cleanup_history` nutzt `all_done`.
  Ein globaler Check bringt keinen Mehrwert.

## DL-03 · Stack-Angleichung: Python 3.13 · SQLAlchemy 2.0 · Airflow 3.4 (Risiken R3/R5 aufgelöst)

- **Paper:** eine gemeinsame Umgebung (C1) – Konflikte als Risiko R3/R5 benannt.
- **Erkenntnis:** Heise lief auf Py 3.11 / SQLAlchemy 1.4 / Airflow 2.7 (`airflow.datasets`), Reddit und Sentiment
  bereits auf Py 3.13 / SQLAlchemy 2 / Airflow-3-SDK. Airflow 3.4 verlangt SQLAlchemy ≥ 2.0.50; der mitgelieferte
  Snowflake-Provider verlangt < 2.1.
- **Entscheidung:** Ziel-Stack = Reddit/Sentiment-Stand; Heise wird **lokal** angehoben (Branch
  `upgrade/py313-sqla2-airflow3`, Patch in `docs/patches/`). SQLAlchemy `>=2.0.50,<2.1`. Ein `uv.lock` für alles;
  Build prüft, dass Heises `requirements.txt` erfüllt ist.
- **Heise-Änderungen:** `airflow.sdk.Asset`/`dag`/`task`; `huggingface_hub.snapshot_download` statt entfernter
  sentence-transformers-Funktion; Dockerfile/Compose auf Airflow 3 (api-server, dag-processor, JWT-Secret,
  Simple Auth Manager). Tests: 85 ok / 16 skipped, DB-Integrationstests grün.
- **Konsequenzen:** Embeddings können wegen neuer Modell-/Bibliotheksversionen minimal abweichen → mit der Gruppe
  besprechen. Fallback falls künftig unvereinbar: einzelne Komponente via `@task.external_python`.

## DL-04 · Eigene Team-DAGs statt „Erweiterung des News-DAGs“

- **Paper:** bestehenden News-DAG um die anderen Schritte erweitern.
- **Entscheidung:** `news_ingestion`/`news_clustering` liegen in diesem Repo und rufen nur die öffentlichen
  Funktionen von Heise auf (`src.rss_pipeline`, `src.embeddings`, `src.analysis`). Die Original-DAG-Dateien werden
  nicht geladen (keine Doppelausführung). Tasks entsprechen 1:1 den Heise-DAGs.
- **Konsequenzen:** Gruppe behält ihren Standalone-Betrieb; Signaturänderungen an diesen Funktionen müssen uns
  gemeldet werden (Tests in `tests/test_dags.py` fangen Importfehler ab).

## DL-05 · Reddit: unveränderter Team-DAG via `TriggerDagRunOperator` (Abweichung vom Plan)

- **Plan:** Original-DAGs nicht laden, eigener DAG ruft die Reddit-API.
- **Erkenntnis:** `reddit_collection_progress` ist bereits Airflow-3-nativ und bildet die Job-Fortschrittslogik der
  Orchestrierungs-API (Phasen, `WAITING_FOR_USER` bei Captcha, `progress_version >= 2`) vollständig ab. Nachbauen
  hieße Duplizieren.
- **Entscheidung:** DAG per relativem Symlink (`dags/teams/`) unverändert eingebunden. Unser `reddit_ingestion`
  triggert ihn (deferrable, `wait_for_completion`, Timeout 25 h) und emittiert danach Asset `reddit-comments`.
  Die Reddit-API läuft als supervisord-Prozess (`127.0.0.1:8081`, Bearer `RH_API_TOKEN`); Connection
  `reddit_service` kommt aus der Umgebung (`AIRFLOW_CONN_REDDIT_SERVICE`).
- **Verifiziert:** Job-Submit, Fortschritts-Polling, Captcha-Erkennung → Warten auf Benutzer (VNC).

## DL-06 · Sentiment-Betrieb: kostenlos mit lokalem Jev-Ersatz + Ollama nativ auf dem Host

- **Erkenntnis:** Provider `jev` (OpenRouter, kostenpflichtig) und `llm` (Ollama `qwen3.8:27b-mlx`, nur nativ
  auf Apple Silicon) sind in `code/hybrid` fest verdrahtet; Jev ist einer von drei Pflicht-Entscheidern und
  lässt sich ohne Codeänderung nicht abschalten. MLX läuft nicht im Linux-Container.
- **Betrachtete Varianten:** A Stub für beide · B echtes Jev + LLM-Ersatz · C echtes Jev + Ollama nativ ·
  D Ollama mit kleinerem Modell im Container · **E lokaler Jev-Ersatz + Ollama nativ**.
- **Entscheidung:** **E** als Standard (`SENTIMENT_MODE=local`), weil keine laufenden Kosten gewünscht sind.
  `services/jev_local.py` implementiert die Jev-Decisions-API (`POST /decisions`, `choice`-Fragen) und lässt
  Ollama Jevs eigene Frage und Kriterien beantworten (Wahrscheinlichkeit je Option, strukturierte Ausgabe).
  Umlenkung nur über TOML (`base_url`, eigener Modellname, Platzhalter-Key aus `JEV_LOCAL_API_KEY`) –
  kein Eingriff in den Gruppen-Code. `real` (C, echtes Jev) bleibt optional, `stub` für Entwicklung/CI.
- **Trade-offs:** Der Jev-Ersatz ist fachlich **nicht** Jev: Er nutzt dasselbe LLM wie die Eskalation (anderer
  Prompt), die Entscheider sind damit weniger unabhängig, und jeder Text läuft durch das 27B-Modell (langsam →
  kleine Limits je Lauf). Ergebnisse sind über `provider_version = local/jev-ollama-…` eindeutig
  gekennzeichnet und werden nie mit echten Jev-Bewertungen aus dem Cache vermischt.
- **Konsequenzen:** Host braucht Ollama mit dem 27B-Modell (≈ 20 GB RAM zusätzlich); Betrieb an einen
  Apple-Silicon-Mac gebunden (→ CR-S1). Keine Texte verlassen das System. Konfigurationsfehler (Ollama/Modell
  fehlt) → `AirflowFailException`, kein Retry. Kostenausweis je Lauf bleibt (zeigt 0).

## DL-06a · Reddit-Sperre: Beispieldaten der Gruppe als Demo-Fallback

- **Erkenntnis (Live-Test 11.12.):** Reddit sperrt den Selenium-Collector aus dem Container per Netzwerk-Sperre
  (kein lösbares Captcha). Der Gruppen-Default wartet nur 120 s und verlangt danach eine Datei `manual-resume`.
- **Entscheidung:** VNC mit Passwort (macOS-Client), Wartezeit 30 min, `make reddit-resume`/`reddit-stop`.
  Für Demos `scripts/import_reddit_sample.py`: importiert die mitgelieferte Sammlung `reddit_heise.db`
  (Stand bis 28.09.2026) und bildet das ältere SQLite-Schema wie die Gruppen-Migrationen ab. Kein Codeeingriff.
- **Konsequenz:** Echter Dauerbetrieb braucht eine Lösung der Reddit-Gruppe (z. B. eingeloggtes Profil, Camoufox,
  anderes Netz) → CR-R4.

## DL-07 · Dashboard (D2): Gruppen-Repo `blindspot-dashboard`, read-only

- **Entscheidung:** Statt eigenem Container (Skizze im Dashboard-README) läuft das Dashboard gemäß C1 als
  supervisord-Prozess (`uvicorn app.main:app`, Port 8050) in derselben Python-Umgebung (FastAPI/uvicorn/psycopg
  sind im `uv.lock`). DB-Zugriff über Rolle `dashboard_ro`: `SELECT` auf `aktualitaet`/`reddit`/`sentiment`,
  Default-Privileges für künftige Tabellen. Beantwortet die offenen Punkte des Dashboard-READMEs
  (gemeinsame DB = `blindspot`, alle drei Schemas, eigener Lese-Benutzer).
- **Erkenntnis:** Das Dashboard liest `reddit.reddit_post_article_match_review`, die kein Repo anlegt.
  Übergangsweise legt `docker/sql/reddit_match_review.sql` die Tabelle leer an (→ CR-D1/CR-R3).
- **Verifiziert:** alle API-Endpunkte 200 gegen Containerdaten; Schreibversuch als `dashboard_ro` wird abgelehnt.

## DL-08 · Repo-Einbindung über Nachbarordner statt Git-Submodules

- **Erkenntnis:** Kein Git-Zugriff auf die Gruppen-Repos (ZIP-Stände).
- **Entscheidung:** Pfade per `.env`, BuildKit `additional_contexts`; im Image identisches Layout unter
  `/opt/blindspot/`, damit relative `path`-Quellen im `uv.lock` gelten. Später → Submodules mit festen Commits.

## DL-09 · Betriebsdetails

- `RSS_SCRAPER_DRY_RUN=false` (Heise-Code-Default ist `true` → sonst wird nichts gescrapt).
- pgvector wird als Superuser im Schema `aktualitaet` angelegt (Heise-Migration verlangt das; nie in `public`).
- Alle Ports nur an `127.0.0.1`; Secrets nur in `.env` (nicht versioniert); lokale Defaults sind Platzhalter.
- Schedules lokal leer (manuell); Produktivprofil: News `*/30 * * * *`, Clustering `@daily` oder `asset`,
  Reddit `@daily`, Sentiment asset-getriggert.

---

## Change Requests an die Gruppen (nächstes Treffen)

| ID | Gruppe | Anliegen |
|---|---|---|
| CR-H1 | Heise | Upgrade-Patch `docs/patches/0001-…patch` übernehmen (Py 3.13, SQLAlchemy 2, Airflow 3, `huggingface_hub`); Auswirkung auf Embeddings prüfen |
| CR-H2 | Heise | README nennt „`topic_clustering` täglich 03:00“, der DAG ist aber Dataset-getriggert – vereinheitlichen |
| CR-H3 | Heise | `RSS_SCRAPER_DRY_RUN` Default `true` dokumentieren oder auf `false` setzen |
| CR-R1 | Reddit | `DATABASE_URL` vs. `RH_DATABASE_URL` vereinheitlichen |
| CR-R2 | Reddit | Quellschema `aktualitaet` ist hart codiert → konfigurierbar machen |
| CR-R3 | Reddit/Dashboard | `reddit_post_article_match_review` gehört ins Reddit-Schema-Init (oder Dashboard verzichtet darauf) |
| CR-S1 | Sentiment | Provider `jev`/`llm` per Config deaktivierbar (macht den Jev-Ersatz überflüssig); Ollama-Modell ohne MLX-Zwang wählbar (für Betrieb ohne Mac) |
| CR-S2 | Sentiment | Jev-Kosten in `RunSummary` aufnehmen (heute nur je Bewertung in `metrics`) |
| CR-S3 | Sentiment | Einstieg `relevancy` (Heise-Bezug/Wertung/Polarität, Schema `relevancy`): bewusst **nicht** integriert – kein Verbraucher (Dashboard liest `relevancy` nicht), Jev-only und `base_url` nicht konfigurierbar → nur kostenpflichtig über OpenRouter. Klären: Soll das Dashboard Relevanz zeigen? `base_url` konfigurierbar machen (dann kostenlos über `services/jev_local.py`, der dafür noch den Ja/Nein-Fragetyp braucht) |
| CR-D1 | Dashboard | Abhängigkeit zu `match_review` klären (siehe CR-R3); Start ohne eigenen Container dokumentieren |
| CR-A1 | Alle | Gemeinsames Schema-Dokument (R1) und Git-Remotes für Submodules |
| CR-R4 | Reddit | Umgang mit Reddit-Netzwerksperren im Container (Login-Profil/Camoufox/Proxy?); Captcha-Fortsetzen per API statt Datei `manual-resume` |

## Offene Risiken

- RAM: Embedding/Clustering/Sentiment-Modelle gleichzeitig mit Chromium → Pool `ml_heavy` begrenzt; ≥ 8 GB nötig.
- Reddit-Captcha erfordert manuellen Eingriff (VNC); unbeaufsichtigter Betrieb nur mit Wartezeit-Toleranz.
- Image ~6.8 GB (torch, Chromium ×2: Debian für Reddit/Selenium, Playwright für Heise).
