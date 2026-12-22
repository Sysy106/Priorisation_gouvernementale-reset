import os
from pathlib import Path
from sqlalchemy import create_engine

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent

for env_path in (BASE_DIR / ".env", PROJECT_ROOT / ".env"):
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

DATA_DIR = BASE_DIR / "data"
PROCESSED_DIR = DATA_DIR / "processed"
ROOT_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
ROOT_EXPORTS_DIR = PROJECT_ROOT / "exports_pnd"

PG_HOST = os.getenv("POSTGRES_HOST", os.getenv("PGHOST", "localhost"))
PG_PORT = os.getenv("POSTGRES_PORT", os.getenv("PGPORT", "5432"))
PG_DB = os.getenv("POSTGRES_DB", os.getenv("PGDATABASE", "priorisation_pnd"))
PG_USER = os.getenv("POSTGRES_USER", os.getenv("PGUSER", "postgres"))
PG_PASSWORD = os.getenv("POSTGRES_PASSWORD", os.getenv("PGPASSWORD", "1258"))

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql+psycopg2://{PG_USER}:{PG_PASSWORD}@{PG_HOST}:{PG_PORT}/{PG_DB}",
)


def get_engine():
    try:
        eng = create_engine(DATABASE_URL, pool_pre_ping=True)
        with eng.connect():
            return eng
    except Exception:
        return None
