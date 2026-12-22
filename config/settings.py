import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")

# --- Apify & MinIO (lus exclusivement depuis .env) ---
APIFY_API_TOKEN = os.getenv("APIFY_API_TOKEN", "")
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "http://localhost:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "pnd-raw-facebook")
MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() == "true"

# --- Périmètre temporel (sans filtre horaire) ---
DATE_FROM = os.getenv("DATE_FROM", "2026-01-01")
DATE_TO = os.getenv("DATE_TO", "2026-12-15")

# --- Paramètres de collecte par lots ---
MAX_POSTS_PER_PAGE = int(os.getenv("MAX_POSTS_PER_PAGE", "300"))
MAX_COMMENTS_PER_POST = int(os.getenv("MAX_COMMENTS_PER_POST", "100"))
BATCH_SIZE_POST_URLS = int(os.getenv("BATCH_SIZE_POST_URLS", "50"))

# --- Référentiel des 64 Effets Attendus ---
REFERENTIEL_EXCEL_PATH = PROJECT_ROOT / "data" / "referentiel" / "referentiel_pnd_64_ea.xlsx"
TOP_N_PRIORITIES = int(os.getenv("TOP_N_PRIORITIES", "25"))

# --- Poids du score de priorité [0, 1] ---
WEIGHT_ATTENTION = 0.15
WEIGHT_ENGAGEMENT = 0.25
WEIGHT_REACTION = 0.25
WEIGHT_NEGATIVITY = 0.35