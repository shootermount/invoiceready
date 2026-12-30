"""Paths and settings. Everything can be overridden with environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = ROOT / "backend" / "rules.yaml"
TRADE_NAMES_CSV = ROOT / "data" / "raw" / "trade_name.csv"
SAMPLE_DIR = ROOT / "data" / "sample"
ARTIFACTS_DIR = ROOT / "backend" / "ml" / "artifacts"
FRONTEND_DIST = ROOT / "frontend" / "dist"

DB_PATH = Path(os.getenv("INVOICEREADY_DB", ROOT / "data" / "invoiceready.db"))

# LLM: "auto" uses Ollama when it answers, "off" never calls it.
LLM_MODE = os.getenv("INVOICEREADY_LLM", "auto").lower()
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_CUSTOMERS = 5_000
MAX_INVOICES = 100_000
