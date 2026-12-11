# Blindspot Monitor – lokale Gesamtintegration

Integrations-Repo der Gruppe **Architektur & Ausgabe**. Es verbindet die Teilprojekte der anderen Gruppen
zu **einem** lokal lauffähigen System – ohne deren Code zu verändern (Ausnahme Heise-Upgrade, siehe unten):

| Gruppe | Repo (Nachbarordner) | Rolle im System |
|---|---|---|
| News/Aktualität | `../fhdw-ip-heise-import-refactoring` | RSS-Import, Scraping, Embeddings, Themen-Clustering → Schema `aktualitaet` |
| Reddit | `../reddit-integrationsprojekt-master` | Reddit-Posts/Kommentare zu heise-Artikeln → Schema `reddit` |
| Sentiment | `../Master_Q3_26_IP_Sentiment-main` | Sentiment je Post/Kommentar → Schema `sentiment` |
| Ausgabe | `../blindspot-dashboard` | Redaktions-Dashboard (FastAPI, nur lesend) |

Architektur gemäß Paper: **C1** (ein Container, supervisord + tini), **eine** Python-3.13-Umgebung (`uv.lock`),
**eine** PostgreSQL-16-Instanz mit pgvector, Orchestrierung mit **Airflow 3.4**, Dashboard entkoppelt (**D2**).
Abweichungen vom Paper sind in [`docs/decision-log.md`](docs/decision-log.md) begründet.

```
┌──────────────────────────── Container "blindspot" (supervisord) ─────────────────────────────┐
│ Airflow api-server :8080 · scheduler · dag-processor · triggerer   (LocalExecutor)            │
│   news_ingestion ──Asset articles-ready──▶ news_clustering (optional asset-getriggert)        │
│   reddit_ingestion ──TriggerDagRun──▶ reddit_collection_progress (Team-DAG, unverändert)      │
│        └──Asset reddit-comments──▶ sentiment_scoring                                          │
│ reddit-api :8081 (Selenium/Chromium auf Xvfb :99, VNC :5900) · jev-local :18435 (→ Ollama)    │
│ dashboard :8050 (Rolle dashboard_ro)                                                          │
│ PostgreSQL 16 + pgvector: DB airflow | DB blindspot (aktualitaet · reddit · sentiment)        │
└──────────────────────────────── Volume blindspot-data ───────────────────────────────────────┘
```

## Anleitung: lokal starten

### 1. Voraussetzungen

| Was | Wozu | Hinweis |
|---|---|---|
| **Docker** (Docker Desktop oder Colima) | Container | **≥ 12 GB RAM**, ≥ 6 CPUs, ~30 GB Platz für die VM. Colima: `colima start --cpu 6 --memory 12 --disk 60` |
| `git`, `make` | Repos, Befehle | macOS: `xcode-select --install` |
| **Ollama** + Modell `qwen3.8:27b-mlx` | Sentiment (Standardmodus `local`) | nur **Apple Silicon** mit ≥ 32 GB RAM; sonst `SENTIMENT_MODE=stub` (siehe unten) |
| `uv` (optional) | nur für Entwicklung/Tests | `brew install uv` |

Gemessen auf einem MacBook (Apple Silicon, 48 GB): Image ~7 GB, erster Build ~15–30 min.

### 2. Repos nebeneinander auschecken

Alle Repos liegen als **Geschwister in einem Ordner**, mit genau diesen Ordnernamen (sonst Pfade in `.env`
anpassen: `HEISE_REPO`, `REDDIT_REPO`, `SENTIMENT_REPO`, `DASHBOARD_REPO`):

```
Integrationsprojekt/
├── blindspot-monitor/                   ← dieses Repo
├── blindspot-dashboard/                 ← Ausgabe (Dashboard)
├── fhdw-ip-heise-import-refactoring/    ← News/Aktualität (+ Upgrade-Patch, Schritt 3)
├── Master_Q3_26_IP_Sentiment-main/      ← Sentiment
└── reddit-integrationsprojekt-master/   ← Reddit
```

```bash
mkdir Integrationsprojekt && cd Integrationsprojekt
git clone <URL-blindspot-monitor>   blindspot-monitor
git clone <URL-dashboard>           blindspot-dashboard
git clone <URL-heise>               fhdw-ip-heise-import-refactoring
git clone <URL-sentiment>           Master_Q3_26_IP_Sentiment-main
git clone <URL-reddit>              reddit-integrationsprojekt-master
```

### 3. Heise-Upgrade-Patch anwenden

Der Heise-Stand (Python 3.11, SQLAlchemy 1.4, Airflow 2) passt nicht in die gemeinsame Umgebung
(Python 3.13, SQLAlchemy 2, Airflow 3.4). Bis die Heise-Gruppe das Upgrade übernimmt, liegt es als Patch bei:

```bash
cd fhdw-ip-heise-import-refactoring
git switch -c upgrade/py313-sqla2-airflow3
git am ../blindspot-monitor/docs/patches/0001-Upgrade-auf-Python-3.13-SQLAlchemy-2.0-und-Airflow-3.patch
cd ..
```

(Ohne Git, z. B. ZIP-Stand: `patch -p1 < ../blindspot-monitor/docs/patches/0001-*.patch`.)
Hat die Heise-Gruppe das Upgrade bereits übernommen, entfällt dieser Schritt.

### 4. Ollama einrichten (Sentiment-Modus `local`)

```bash
brew install ollama && brew services start ollama   # oder App von https://ollama.com/download
ollama pull qwen3.8:27b-mlx                         # ~18 GB
curl http://127.0.0.1:11434/api/version             # muss antworten
```

Kein Apple Silicon / zu wenig RAM? In `.env` `SENTIMENT_MODE=stub` setzen – dann läuft alles ohne Ollama,
die Sentiment-Werte sind aber nur Platzhalter.

### 5. Konfigurieren und starten

```bash
cd blindspot-monitor
cp .env.example .env     # Standardwerte passen lokal; ggf. Ports anpassen (z. B. AIRFLOW_PORT=18088)
make up                  # baut das Image und startet den Container
make ps                  # alle Dienste RUNNING? (Init beim ersten Start dauert 1–2 min)
```

| Dienst | URL | Zugang |
|---|---|---|
| Airflow | http://localhost:8080 (`AIRFLOW_PORT`) | `admin` / `admin` |
| Dashboard | http://localhost:8050 (`DASHBOARD_PORT`) | – |
| VNC (Reddit-Captcha) | `vnc://localhost:5900` | Passwort `blindspot` (`VNC_PASSWORD`) |
| PostgreSQL | `localhost:15432`, DB `blindspot` | `app` / `blindspot`, lesend `dashboard_ro` / `dashboard` |

Alle Ports sind nur an `127.0.0.1` gebunden. Der erste Start initialisiert idempotent: Cluster, Rollen, DBs,
Schemas, pgvector → Heise-Migrationen → Reddit-Schema → `docker/sql/*.sql` → Airflow-Metadaten → Pool `ml_heavy`.

### 6. Pipeline ausführen (Demo-Ablauf)

Lokal sind alle Schedules leer, also nur manuell (Produktiv-Werte stehen in `.env.example`):

```bash
make trigger-news         # 1. RSS → Scraping → Embeddings (~5–15 min)
make trigger-clustering   # 2. Themen-Clustering + Ereignisse (nach 1.)
make trigger-reddit       # 3. Reddit-Sammlung; danach startet sentiment_scoring automatisch
#   oder, wenn Reddit blockt:
make import-reddit-sample # 3b. Beispielsammlung der Reddit-Gruppe laden …
make trigger-sentiment    #     … und Sentiment direkt starten (~6–7 min je Lauf)
```

Fortschritt in Airflow (DAG-Ansicht), Ergebnisse im Dashboard. Jeder Sentiment-Lauf bewertet höchstens
20 Posts / 50 Kommentare (`config/sentiment.local.toml`); für mehr Ergebnisse erneut auslösen oder Limits erhöhen.

**Reddit-Captcha:** Blockiert Reddit, wartet der Team-DAG `reddit_collection_progress` im Zustand
`WAITING_FOR_USER`. Per VNC (macOS: Finder → `⌘K` → `vnc://localhost:5900`, Passwort `blindspot`) das Captcha im
Chromium lösen, bis eine normale Reddit-Seite zu sehen ist, dann **`make reddit-resume`** (`make reddit-stop`
bricht ab). Ohne Signal gibt der Lauf nach `RH_CAPTCHA_MANUAL_TIMEOUT_SECONDS` (Default 1800 s) auf.

**Reddit blockiert („You've been blocked by network security“, kein Captcha):** IP-/Bot-Sperre, per VNC nicht
lösbar → `make reddit-stop`, dann `make import-reddit-sample` (386 Posts, 11.975 Kommentare, 85 Matches aus
`reddit_heise.db` der Reddit-Gruppe; `ARGS=--replace` überschreibt vorhandene Reddit-Daten).

### 7. Stoppen und Aufräumen

```bash
make down     # stoppt den Container, Daten bleiben im Volume blindspot-data
make reset    # löscht ALLES (DB, Logs, Modell-Cache)
```

### Fehlerbehebung

| Problem | Lösung |
|---|---|
| `port is already allocated` | Port in `.env` ändern (`AIRFLOW_PORT`, `DASHBOARD_PORT`, `VNC_PORT`, `POSTGRES_HOST_PORT`) |
| `Cannot connect to the Docker daemon` (Colima) | `colima start`; ggf. `export DOCKER_HOST=unix://$HOME/.colima/default/docker.sock` |
| Build bricht mit „Heise-Requirement verletzt“ ab | Schritt 3 (Heise-Patch) fehlt |
| `sentiment_scoring` scheitert sofort: „Ollama … not reachable / does not serve …“ | Ollama starten bzw. `ollama pull qwen3.8:27b-mlx`; oder `SENTIMENT_MODE=stub` |
| Container wird beendet / Tasks „killed“ | Docker-RAM erhöhen (≥ 12 GB) |
| VNC fragt nach Passwort | `blindspot` (bzw. `VNC_PASSWORD` aus `.env`) |

## Sentiment-Modi (`SENTIMENT_MODE` in `.env`)

**`local` (Standard, kostenlos)** – nichts verlässt den Rechner, kein API-Key:

1. **Ollama nativ auf dem Mac** (Schritt 4; MLX läuft nicht im Container). Der Container erreicht Ollama über
   `host.docker.internal:11434` (getestet mit Colima, auch wenn Ollama nur an 127.0.0.1 lauscht).
2. **Jev-Ersatz** `services/jev_local.py` (supervisord-Dienst `jev-local`, 127.0.0.1:18435) spricht die
   Jev-Decisions-API und beantwortet Jevs Frage/Kriterien mit Ollama (`JEV_LOCAL_MODEL`). Die Pipeline der Gruppe
   bleibt unverändert; nur `config/sentiment.local.toml` lenkt den Provider `jev` dorthin. In der DB steht als
   `provider_version` `local/jev-ollama-qwen3.8-27b` – nie mit echtem Jev verwechselbar. Kosten: 0.
   Achtung: Jeder Text läuft durch das 27B-Modell (Sekunden je Text) → kleine Limits je Lauf.

**`real`** – echtes Jev über OpenRouter (**kostenpflichtig**, ~0,000017 USD je Text) + Ollama wie oben.
Nur bewusst einsetzen: `OPENROUTER_API_KEY` in `.env`, Ausgabenlimit am Key setzen.

Limits je Lauf (`max_posts`/`max_comments`) stehen in `config/sentiment.<modus>.toml`. Kosten jedes Laufs
stehen im Task-Log und im XCom (`jev_calls`, `jev_cost_usd`; bei `local`/`stub` immer 0); einzeln pro
Bewertung in `sentiment."Comment_Sentiment".metrics->>'cost_usd'` (`provider_name = 'jev'`).
Fehlen Key oder Ollama-Modell, scheitert `sentiment_scoring` sofort (ohne Retry) mit klarer Meldung.

**`stub`** – kostenloser Ersatz für Jev und Ollama (`stubs/sentiment_stub.py`, deterministische Fake-Werte)
für Entwicklung/CI ohne Key; Ergebnisse sind fachlich wertlos.

## Entwicklung

```bash
uv sync                 # gleiche Umgebung wie im Image (Python 3.13)
make test               # DAG-Import, Struktur, Asset-Kette, Pool-Policy, Jev-Ersatz
```

| Pfad | Inhalt |
|---|---|
| `dags/` | Team-DAGs (O3+), `blindspot_common/` (Assets, Config), `teams/` (Symlinks auf unveränderte Gruppen-DAGs) |
| `airflow_local_settings.py` | Cluster-Policy: ML-Tasks → Pool `ml_heavy` (1 Slot) |
| `docker/` | `entrypoint.sh`, `env.sh` (alle Laufzeitvariablen), Init-Skripte, `supervisord.conf`, `sql/` |
| `config/` | Sentiment-TOMLs für `local`/`real`/`stub` |
| `services/jev_local.py` | Kostenloser Jev-Ersatz (Jev-API → Ollama) |
| `scripts/check_heise_requirements.py` | Build-Check: Heise-`requirements.txt` ⊆ `uv.lock` |
| `docs/decision-log.md` | Architekturentscheidungen + Change Requests an die Gruppen |
| `docs/patches/` | Heise-Upgrade (Py 3.13 / SQLAlchemy 2 / Airflow 3) zur Übergabe |

Änderungen an Gruppen-Repos werden beim nächsten `make up` ins Image übernommen (Build-Kontexte).
