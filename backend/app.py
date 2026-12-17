"""FastAPI application for Sélectif ChromaDB RAG + Custom Data Studio."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.chunker import extract_text_from_bytes
from backend.config import ALLOWED_EXTENSIONS, MAX_UPLOAD_BYTES, STATIC_DIR
from backend.mcp_server import create_mcp_router
from backend.rag import run_rag_query
from backend.vector_store import VectorStore

load_dotenv()

store: VectorStore | None = None


def get_store() -> VectorStore:
    global store
    if store is None:
        store = VectorStore()
        store.seed_if_empty()
    return store


@asynccontextmanager
async def lifespan(_app: FastAPI):
    get_store()
    yield


app = FastAPI(
    title="Sélectif AI — ChromaDB RAG & Custom Data Register",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS", "DELETE"],
    allow_headers=["*"],
)

if not STATIC_DIR.exists():
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(create_mcp_router(get_store))


class RagQueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10)
    source_type: Optional[str] = Field(default="all")
    category: Optional[str] = Field(default="all")
    provider: str = Field(default="local")
    api_key: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)
    base_url: Optional[str] = Field(default=None)


class TextIngestRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    text: str = Field(..., min_length=10, max_length=500000)
    category: str = Field(default="custom", max_length=60)


class CatalogItemRequest(BaseModel):
    brand: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=150)
    category: str = Field(default="skincare")
    offer_type: str = Field(default="discount")
    offer_badge: str = Field(default="-15% CODE", max_length=30)
    promo_code: str = Field(default="NEW15", max_length=40)
    offer_summary: str = Field(default="Verified custom partner offer", max_length=200)
    price: float = Field(..., gt=0)
    original_price: Optional[float] = Field(default=None, ge=0)
    delivery_speed: str = Field(default="2day")
    image: Optional[str] = Field(default="")
    notes: str = Field(..., min_length=5, max_length=10000)


@app.get("/", include_in_schema=False)
async def serve_index():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
async def health():
    vs = get_store()
    return {"status": "ok", "vector_db": vs.get_stats()}


@app.get("/api/catalog")
async def get_catalog():
    vs = get_store()
    return vs.get_full_catalog()


@app.post("/api/catalog/item")
async def add_catalog_item(payload: CatalogItemRequest):
    vs = get_store()
    return vs.add_catalog_item(payload.model_dump())


@app.post("/api/rag/query")
async def query_rag(payload: RagQueryRequest):
    vs = get_store()
    return await run_rag_query(
        store=vs,
        question=payload.question.strip(),
        top_k=payload.top_k,
        source_type=payload.source_type,
        category=payload.category,
        provider=payload.provider,
        api_key=payload.api_key,
        model=payload.model,
        base_url=payload.base_url,
    )


@app.post("/api/ingest/text")
async def ingest_text(payload: TextIngestRequest):
    vs = get_store()
    try:
        result = vs.ingest_text_source(
            title=payload.title,
            text=payload.text,
            source_type="note",
            category=payload.category,
        )
        return {"status": "indexed", **result, "stats": vs.get_stats()}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/ingest/file")
async def ingest_file(
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    category: str = Form(default="custom"),
):
    vs = get_store()
    filename = file.filename or "upload.txt"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Supported: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        max_mb = MAX_UPLOAD_BYTES // (1024 * 1024)
        raise HTTPException(status_code=400, detail=f"File exceeds {max_mb} MB limit.")
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        extracted = extract_text_from_bytes(filename, raw)
        doc_title = (title or "").strip() or filename
        result = vs.ingest_text_source(
            title=doc_title,
            text=extracted,
            source_type="upload",
            category=category,
        )
        return {
            "status": "indexed",
            "characters_extracted": len(extracted),
            **result,
            "stats": vs.get_stats(),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to process file: {exc}") from exc


@app.get("/api/sources")
async def list_sources():
    vs = get_store()
    return {"sources": vs.list_sources(), "stats": vs.get_stats()}


@app.get("/api/sources/{source_id}")
async def inspect_source(source_id: str):
    vs = get_store()
    chunks = vs.get_source_chunks(source_id)
    if not chunks:
        raise HTTPException(status_code=404, detail="Source not found.")
    return {"source_id": source_id, "chunks": chunks}


@app.delete("/api/sources/{source_id}")
async def remove_source(source_id: str):
    vs = get_store()
    deleted = vs.delete_source(source_id)
    if deleted == 0:
        raise HTTPException(status_code=404, detail="Source not found.")
    return {"status": "deleted", "chunks_removed": deleted, "stats": vs.get_stats()}


@app.post("/api/sources/reseed")
async def reseed_sources():
    vs = get_store()
    indexed = vs.reseed_defaults()
    return {"status": "reseeded", "chunks_indexed": indexed, "stats": vs.get_stats()}
