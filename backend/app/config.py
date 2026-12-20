"""Runtime paths and environment. No production credential defaults."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
MODEL_DIR = Path(os.getenv("MODEL_DIR", ROOT / "models"))
RAW_DIR = ROOT / "data" / "raw"
DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{ROOT / 'data' / 'retailiq.db'}"
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
