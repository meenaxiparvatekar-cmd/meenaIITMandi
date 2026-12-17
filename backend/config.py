"""Configuration constants for the Sélectif RAG application."""

import os
from pathlib import Path

IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))

if IS_VERCEL:
    # Only redirect HOME to /tmp if no prebuilt ONNX cache exists in HOME (e.g. non-container runtime)
    _home_cache = Path.home() / ".cache" / "chroma" / "onnx_models" / "all-MiniLM-L6-v2"
    if not _home_cache.exists():
        os.environ.setdefault("HOME", "/tmp")
        os.environ.setdefault("XDG_CACHE_HOME", "/tmp/.cache")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"
SEED_CATALOG_PATH = DATA_DIR / "seed_catalog.json"

if IS_VERCEL:
    RUNTIME_DIR = Path("/tmp/selectif")
    UPLOADS_DIR = RUNTIME_DIR / "uploads"
    CHROMA_DIR = RUNTIME_DIR / "chroma_db"
    CUSTOM_CATALOG_PATH = RUNTIME_DIR / "custom_catalog.json"
    MAX_UPLOAD_BYTES = 4 * 1024 * 1024  # 4 MB (within Vercel's 4.5 MB body limit)
else:
    UPLOADS_DIR = DATA_DIR / "uploads"
    CHROMA_DIR = BASE_DIR / "chroma_db"
    CUSTOM_CATALOG_PATH = DATA_DIR / "custom_catalog.json"
    MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB

COLLECTION_NAME = "selectif_knowledge"

CHUNK_SIZE = 700
CHUNK_OVERLAP = 120
ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".pdf"}
