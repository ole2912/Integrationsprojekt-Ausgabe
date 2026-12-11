import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Isolierte Airflow-Umgebung für Parse-Tests (keine echte Metadaten-DB nötig).
_home = tempfile.mkdtemp(prefix="airflow-test-")
os.environ.setdefault("AIRFLOW_HOME", _home)
os.environ.setdefault("AIRFLOW__CORE__LOAD_EXAMPLES", "False")
os.environ.setdefault("AIRFLOW__CORE__DAGS_FOLDER", str(ROOT / "dags"))
os.environ.setdefault("AIRFLOW__DATABASE__SQL_ALCHEMY_CONN", f"sqlite:///{_home}/airflow.db")
sys.path.insert(0, str(ROOT))
# Airflow legt den DAGs-Ordner selbst in sys.path; für Tests explizit.
sys.path.insert(0, str(ROOT / "dags"))
