# shellcheck shell=bash
# Zentrale Ableitung aller Laufzeit-Variablen aus wenigen .env-Werten.
# Wird von entrypoint.sh gesourct; supervisord vererbt die Umgebung an alle Dienste.

: "${APP_DB_PASSWORD:=blindspot}"
: "${AIRFLOW_DB_PASSWORD:=airflow}"
: "${DASHBOARD_DB_PASSWORD:=dashboard}"
: "${AIRFLOW_ADMIN_USERNAME:=admin}"
: "${AIRFLOW_ADMIN_PASSWORD:=admin}"
: "${RH_API_TOKEN:=local-dev-token-change-me}"
: "${SENTIMENT_MODE:=local}"
: "${RH_ENABLE_VNC:=true}"
: "${VNC_PASSWORD:=blindspot}"
: "${RH_HEADLESS:=false}"
: "${AIRFLOW_PARALLELISM:=6}"
: "${DATA_DIR:=/var/lib/blindspot}"
export APP_DB_PASSWORD AIRFLOW_DB_PASSWORD DASHBOARD_DB_PASSWORD AIRFLOW_ADMIN_USERNAME AIRFLOW_ADMIN_PASSWORD \
  RH_API_TOKEN SENTIMENT_MODE RH_ENABLE_VNC VNC_PASSWORD RH_HEADLESS AIRFLOW_PARALLELISM DATA_DIR

export PGHOST=127.0.0.1 PGPORT=5432
export DB_URL_APP="postgresql+psycopg://app:${APP_DB_PASSWORD}@127.0.0.1:5432/blindspot"

# --- Airflow ---------------------------------------------------------------
export AIRFLOW__DATABASE__SQL_ALCHEMY_CONN="postgresql+psycopg2://airflow:${AIRFLOW_DB_PASSWORD}@127.0.0.1:5432/airflow"
export AIRFLOW__CORE__EXECUTOR=LocalExecutor
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export AIRFLOW__CORE__DAGS_FOLDER="${BLINDSPOT_HOME}/dags"
export AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION=False
export AIRFLOW__CORE__PARALLELISM="${AIRFLOW_PARALLELISM}"
export AIRFLOW__CORE__EXECUTION_API_SERVER_URL=http://localhost:8080/execution/
export AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_USERS="${AIRFLOW_ADMIN_USERNAME}:admin"
export AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE="${AIRFLOW_HOME}/simple_auth_manager_passwords.json"
export AIRFLOW__API__WORKERS=1
export AIRFLOW__API__SECRET_KEY="${AIRFLOW__API__SECRET_KEY:-local-dev-secret-change-me}"
export AIRFLOW__API_AUTH__JWT_SECRET="${AIRFLOW__API_AUTH__JWT_SECRET:-local-dev-jwt-secret-change-me-32bytes}"
export AIRFLOW__LOGGING__BASE_LOG_FOLDER="${DATA_DIR}/logs/airflow"
export AIRFLOW__DAG_PROCESSOR__REFRESH_INTERVAL=60
# HttpHook übernimmt `extra` als Header -> Bearer-Token für die Reddit-API.
export AIRFLOW_CONN_REDDIT_SERVICE="{\"conn_type\": \"http\", \"host\": \"127.0.0.1\", \"port\": 8081, \"schema\": \"http\", \"extra\": {\"Authorization\": \"Bearer ${RH_API_TOKEN}\"}}"

# --- Heise (News) ----------------------------------------------------------
export ARTICLES_DB_MODE=local
export ARTICLES_POSTGRES_USER=app ARTICLES_POSTGRES_PASSWORD="${APP_DB_PASSWORD}"
export ARTICLES_POSTGRES_DB=blindspot ARTICLES_POSTGRES_HOST=127.0.0.1 ARTICLES_POSTGRES_PORT=5432
export ARTICLES_POSTGRES_SCHEMA=aktualitaet
export RSS_SCRAPER_DRY_RUN="${RSS_SCRAPER_DRY_RUN:-false}"

# --- Reddit ----------------------------------------------------------------
export RH_DATABASE_URL="${DB_URL_APP}" RH_DATABASE_SCHEMA_NAME=reddit
export RH_ARTICLE_SOURCE_MODE=shared RH_ARTICLE_SOURCE_SHARED_DATABASE_URL="${DB_URL_APP}"
export RH_API_TOKEN RH_ENABLE_VNC RH_HEADLESS
export RH_API_JOBS_DB="${DATA_DIR}/reddit/orchestration.sqlite"
export RH_BROWSER_BACKEND="${RH_BROWSER_BACKEND:-selenium}"
export RH_CHROME_PATH=/usr/bin/chromium RH_BROWSER_CHROMEDRIVER_PATH=/usr/bin/chromedriver
export RH_USE_CHROME_PROFILE=true RH_CHROME_PROFILE_DIR="${DATA_DIR}/reddit/chrome-profile"
# Wartezeit auf Captcha-Lösung per VNC (Gruppen-Default 120 s ist zu knapp); 0 = unbegrenzt
export RH_CAPTCHA_MANUAL_TIMEOUT_SECONDS="${RH_CAPTCHA_MANUAL_TIMEOUT_SECONDS:-1800}"
export RH_LOG_DIR="${DATA_DIR}/logs/reddit" RH_RUN_LOCK_FILE="${DATA_DIR}/reddit/reddit-heise.lock"

# --- Sentiment -------------------------------------------------------------
export SENTIMENT_MODE HYBRID_SENTIMENT_DATABASE_URL="${DB_URL_APP}"
export HYBRID_SENTIMENT_CONFIG="${HYBRID_SENTIMENT_CONFIG:-${BLINDSPOT_HOME}/config/sentiment.${SENTIMENT_MODE}.toml}"
export SENTIMENT_STUB_AUTOSTART=false JEV_LOCAL_AUTOSTART=false
case "${SENTIMENT_MODE}" in
  stub)
    export OPENROUTER_API_KEY="${OPENROUTER_API_KEY:-stub-key-not-billed}"
    export SENTIMENT_STUB_AUTOSTART=true ;;
  local)
    # Platzhalter-Key nur für den lokalen Jev-Ersatz (Pflichtfeld im Jev-Client).
    export JEV_LOCAL_API_KEY=local-not-billed JEV_LOCAL_AUTOSTART=true
    export JEV_LOCAL_OLLAMA_HOST="${JEV_LOCAL_OLLAMA_HOST:-http://host.docker.internal:11434}"
    export JEV_LOCAL_MODEL="${JEV_LOCAL_MODEL:-qwen3.8:27b-mlx}" ;;
esac

# --- Dashboard (read-only) -------------------------------------------------
export DASHBOARD_DB_PASSWORD
export DASHBOARD_DATABASE_URL="postgresql://dashboard_ro:${DASHBOARD_DB_PASSWORD}@127.0.0.1:5432/blindspot"
export VNC_AUTOSTART="${RH_ENABLE_VNC}"
