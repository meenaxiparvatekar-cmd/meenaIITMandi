"""Streamable HTTP MCP server endpoint for ChatGPT, Antigravity, and MCP clients."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from backend.rag import run_rag_query
from backend.vector_store import VectorStore

PROTOCOL_VERSION = "2025-03-26"

TOOLS_SPEC: list[dict[str, Any]] = [
    {
        "name": "search",
        "description": (
            "Search the Sélectif ChromaDB knowledge base (cosmetic brand offers, "
            "promo codes, delivery tracking, and user-uploaded documents). "
            "Returns matching citation candidates with IDs, titles, URLs, and trust scores."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Natural language search query or promo code / brand name.",
                }
            },
            "required": ["query"],
        },
    },
    {
        "name": "fetch",
        "description": (
            "Fetch the full verbatim document or chunk text by ID from ChromaDB "
            "for verification and citation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "description": "The chunk_id or source_id returned by search.",
                }
            },
            "required": ["id"],
        },
    },
    {
        "name": "query_rag_with_citations",
        "description": (
            "Run retrieval-augmented generation against ChromaDB and return a grounded "
            "summary with numbered inline citations [1], [2] and cosine match trust scores."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "User question to answer."},
                "top_k": {
                    "type": "integer",
                    "default": 5,
                    "minimum": 1,
                    "maximum": 10,
                    "description": "Number of citation chunks to retrieve.",
                },
                "source_type": {
                    "type": "string",
                    "default": "all",
                    "enum": ["all", "custom", "catalog", "delivery", "policy"],
                    "description": "Filter retrieval scope.",
                },
            },
            "required": ["question"],
        },
    },
    {
        "name": "add_custom_knowledge",
        "description": (
            "Index custom text, product notes, or policy data directly into ChromaDB "
            "so future queries retrieve and cite it."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Document or note title."},
                "text": {"type": "string", "description": "Full text content to chunk and index."},
                "category": {"type": "string", "default": "custom", "description": "Category tag."},
            },
            "required": ["title", "text"],
        },
    },
    {
        "name": "list_knowledge_sources",
        "description": "List all sources currently indexed in ChromaDB.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _jsonrpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _tool_text(payload: Any, is_error: bool = False) -> dict[str, Any]:
    text = payload if isinstance(payload, str) else json.dumps(payload, indent=2)
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


async def _execute_tool(
    store: VectorStore, name: str, args: dict[str, Any], base_url: str
) -> dict[str, Any]:
    if name == "search":
        query = str(args.get("query", "")).strip()
        if not query:
            return _tool_text("Missing required argument: query", is_error=True)
        hits = store.query(question=query, top_k=5)
        results = [
            {
                "id": h["chunk_id"],
                "title": f"{h['source_name']} ({h['trust_score']}% match)",
                "url": f"{base_url}/#source={h['source_id']}",
                "text": h["text"],
                "source_id": h["source_id"],
                "source_type": h["source_type"],
                "trust_score": h["trust_score"],
            }
            for h in hits
        ]
        return _tool_text({"results": results})

    if name == "fetch":
        target_id = str(args.get("id", "")).strip()
        if not target_id:
            return _tool_text("Missing required argument: id", is_error=True)
        source_id = target_id.split("::chunk_")[0]
        chunks = store.get_source_chunks(source_id)
        if not chunks:
            return _tool_text(f"Source or chunk '{target_id}' not found.", is_error=True)
        matched = [c for c in chunks if c["chunk_id"] == target_id]
        chosen = matched[0] if matched else chunks[0]
        full_text = chosen["text"] if matched else "\n\n".join(c["text"] for c in chunks)
        return _tool_text(
            {
                "id": target_id,
                "title": chosen["source_name"],
                "url": f"{base_url}/#source={source_id}",
                "text": full_text,
                "metadata": {
                    "source_id": source_id,
                    "source_type": chosen["source_type"],
                    "category": chosen["category"],
                    "chunks": len(chunks),
                },
            }
        )

    if name == "query_rag_with_citations":
        question = str(args.get("question", "")).strip()
        if not question:
            return _tool_text("Missing required argument: question", is_error=True)
        top_k = int(args.get("top_k", 5))
        source_type = str(args.get("source_type", "all"))
        res = await run_rag_query(
            store=store, question=question, top_k=top_k, source_type=source_type
        )
        return _tool_text(res)

    if name == "add_custom_knowledge":
        title = str(args.get("title", "")).strip()
        text = str(args.get("text", "")).strip()
        category = str(args.get("category", "custom")).strip() or "custom"
        if not title or len(text) < 5:
            return _tool_text("Both 'title' and 'text' (>=5 chars) are required.", is_error=True)
        indexed = store.ingest_text_source(
            title=title, text=text, source_type="note", category=category
        )
        return _tool_text({"status": "indexed", **indexed})

    if name == "list_knowledge_sources":
        return _tool_text({"sources": store.list_sources(), "stats": store.get_stats()})

    return _tool_text(f"Unknown tool: {name}", is_error=True)


def create_mcp_router(get_store_fn) -> APIRouter:
    router = APIRouter()

    @router.get("/mcp")
    async def mcp_info(request: Request):
        base_url = str(request.base_url).rstrip("/")
        return {
            "name": "Sélectif ChromaDB RAG MCP",
            "protocolVersion": PROTOCOL_VERSION,
            "transport": "streamable-http",
            "endpoint": f"{base_url}/mcp",
            "tools": [t["name"] for t in TOOLS_SPEC],
        }

    @router.post("/mcp")
    async def mcp_rpc(request: Request):
        try:
            body = await request.json()
        except Exception:
            return JSONResponse(
                _jsonrpc_error(None, -32700, "Parse error: invalid JSON"),
                status_code=400,
            )

        store: VectorStore = get_store_fn()
        base_url = str(request.base_url).rstrip("/")

        async def handle_one(msg: dict[str, Any]) -> dict[str, Any] | None:
            method = msg.get("method")
            req_id = msg.get("id")
            params = msg.get("params") or {}

            # JSON-RPC notifications have no id
            if req_id is None:
                return None

            if method == "initialize":
                return _jsonrpc_result(
                    req_id,
                    {
                        "protocolVersion": PROTOCOL_VERSION,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": "selectif-rag-mcp", "version": "1.0.0"},
                    },
                )
            if method == "ping":
                return _jsonrpc_result(req_id, {})
            if method == "tools/list":
                return _jsonrpc_result(req_id, {"tools": TOOLS_SPEC})
            if method == "tools/call":
                tool_name = params.get("name", "")
                tool_args = params.get("arguments") or {}
                result = await _execute_tool(store, tool_name, tool_args, base_url)
                return _jsonrpc_result(req_id, result)

            return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")

        if isinstance(body, list):
            responses = []
            for item in body:
                if isinstance(item, dict):
                    resp = await handle_one(item)
                    if resp is not None:
                        responses.append(resp)
            if not responses:
                return Response(status_code=202)
            return JSONResponse(responses)

        if not isinstance(body, dict):
            return JSONResponse(
                _jsonrpc_error(None, -32600, "Invalid Request"), status_code=400
            )

        resp = await handle_one(body)
        if resp is None:
            return Response(status_code=202)
        return JSONResponse(resp)

    return router
