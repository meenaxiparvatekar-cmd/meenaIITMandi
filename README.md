# Sélectif AI — ChromaDB Vector RAG & Custom Data Register

An AI-enabled cosmetic brand aggregator and custom knowledge-base application built from the **Sélectif** archival design system, powered by **ChromaDB** (`all-MiniLM-L6-v2` ONNX embeddings), **FastAPI**, and verifiable **inline citations for trust**.

## Features

1. **ChromaDB Persistent Vector Store (`./chroma_db`)**
   - Automatically indexes all brand offers, promo codes, courier windows, live delivery milestones, and verification policies on startup.
   - Computes cosine similarity trust scores (`% MATCH`) for every retrieved chunk.

2. **RAG Assistant with Verifiable Citations**
   - Every answer includes clickable inline citations (`[1]`, `[2]`, ...) linked to a **Verified Citations** panel showing source name, source type, chunk index, cosine match score, and exact verbatim excerpts.
   - **Works out-of-the-box with zero API keys** via local grounded synthesis, and optionally supports **Gemini**, **OpenAI-compatible**, or **local Ollama** models in AI Engine Settings.

3. **Put Your Own Data (Custom Data Studio)**
   - **Upload Files**: `.pdf`, `.txt`, `.md`, `.csv`, `.json` (auto-extracted, chunked with overlap, and stored in ChromaDB).
   - **Paste Text / Notes**: Index raw product sheets, ingredient notes, or FAQs immediately.
   - **Add Brand Offer**: Add new products/offers directly to both the live **Discover** register & **Brand Ledger** and the ChromaDB vector index.
   - **Inspect & Manage Sources**: View exact chunked vectors stored in ChromaDB and delete custom sources anytime.

## Quick Start

```powershell
# Activate virtual environment (Python 3.12)
.venv\Scripts\activate

# Start the web server
uvicorn backend.app:app --reload --port 8000
```

Then open `http://localhost:8000` in your browser.

## Cloud Deployment (Public Server)

The repo includes [Dockerfile](Dockerfile) and [render.yaml](render.yaml) ready for cloud hosting:

- **Render (Blueprint / Docker)**: Create a new Blueprint or Web Service connected to `https://github.com/meenaxiparvatekar-cmd/meenaIITMandi` — Render automatically detects `render.yaml` / `Dockerfile` and exposes `/api/health`.
- **Railway / Fly.io / Any Docker Host**: Deploy directly from the `Dockerfile` (listens on `0.0.0.0:$PORT`, defaults to `8000`, with the ChromaDB `all-MiniLM-L6-v2` ONNX model pre-warmed during image build).

## Installing From Scratch

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\uvicorn.exe backend.app:app --port 8000
```
