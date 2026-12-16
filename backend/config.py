"""Configuration constants for the Sélectif RAG application."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
CHROMA_DIR = BASE_DIR / "chroma_db"
STATIC_DIR = BASE_DIR / "static"

SEED_CATALOG_PATH = DATA_DIR / "seed_catalog.json"
CUSTOM_CATALOG_PATH = DATA_DIR / "custom_catalog.json"

COLLECTION_NAME = "selectif_knowledge"

CHUNK_SIZE = 700
CHUNK_OVERLAP = 120
MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB
ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".pdf"}
