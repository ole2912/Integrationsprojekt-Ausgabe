COMPOSE ?= docker compose
REDDIT_REPO ?= ../reddit-integrationsprojekt-master
EXEC    = $(COMPOSE) exec -u blindspot blindspot /opt/blindspot/blindspot-monitor/docker/with-env.sh

.PHONY: help up build down logs ps status trigger-news trigger-clustering trigger-reddit trigger-sentiment reddit-resume reddit-stop import-reddit-sample psql reset test

help:  ## Diese Hilfe
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-20s %s\n", $$1, $$2}'

.env:
	cp .env.example .env
	@echo ".env aus .env.example erzeugt"

build: .env  ## Image bauen
	$(COMPOSE) build

up: .env  ## Stack bauen und starten (Airflow :8080, Dashboard :8050, VNC :5900)
	$(COMPOSE) up -d --build

down:  ## Stack stoppen (Daten bleiben im Volume)
	$(COMPOSE) down

logs:  ## Logs verfolgen
	$(COMPOSE) logs -f --tail=200

ps status:  ## Status aller Prozesse im Container
	$(COMPOSE) exec blindspot supervisorctl -c /opt/blindspot/blindspot-monitor/docker/supervisord.conf status

trigger-news:  ## news_ingestion manuell starten
	$(EXEC) airflow dags trigger news_ingestion

trigger-clustering:  ## news_clustering manuell starten
	$(EXEC) airflow dags trigger news_clustering

trigger-reddit:  ## reddit_ingestion starten (danach automatisch sentiment_scoring)
	$(EXEC) airflow dags trigger reddit_ingestion

reddit-resume:  ## Nach gelöstem Captcha (VNC): Reddit-Lauf fortsetzen
	$(EXEC) bash -c 'touch "$$RH_LOG_DIR/manual-resume"'

reddit-stop:  ## Wartenden Reddit-Lauf abbrechen
	$(EXEC) bash -c 'touch "$$RH_LOG_DIR/manual-stop"'

import-reddit-sample:  ## Beispielsammlung der Reddit-Gruppe (reddit_heise.db) importieren (ARGS=--replace überschreibt)
	$(COMPOSE) cp $(REDDIT_REPO)/reddit_heise.db blindspot:/tmp/reddit_heise.db
	$(EXEC) python /opt/blindspot/blindspot-monitor/scripts/import_reddit_sample.py --sqlite /tmp/reddit_heise.db $(ARGS)

trigger-sentiment:  ## sentiment_scoring direkt starten
	$(EXEC) airflow dags trigger sentiment_scoring

psql:  ## psql auf DB blindspot (Rolle app)
	$(EXEC) bash -c 'PGPASSWORD=$$APP_DB_PASSWORD psql -h 127.0.0.1 -U app -d blindspot'

reset:  ## ALLES löschen inkl. Datenbank und Modell-Cache
	$(COMPOSE) down -v

test:  ## DAG-Tests lokal (uv)
	uv run pytest -q tests
