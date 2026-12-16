"""RAG orchestration with ChromaDB retrieval and verifiable inline citations."""

from __future__ import annotations

import os
import re
import time
from typing import Any

import httpx

from backend.vector_store import VectorStore

GROUNDING_SYSTEM_PROMPT = (
    "You are Sélectif AI, an archival cosmetic & knowledge-base assistant.\n"
    "RULES FOR TRUST & CITATIONS:\n"
    "1. Answer ONLY using facts explicitly present in the numbered CONTEXT SOURCES below.\n"
    "2. Every factual claim, price, promo code, ingredient, delivery status, or quote MUST include "
    "an inline citation marker like [1] or [2] matching the numbered source.\n"
    "3. If the context does not contain enough information to answer, state clearly what is missing "
    "instead of guessing or inventing details.\n"
    "4. Keep the tone crisp, factual, and concise."
)


def _build_citations(retrieved: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build numbered citation objects from retrieved ChromaDB chunks."""
    citations: list[dict[str, Any]] = []
    for idx, chunk in enumerate(retrieved, 1):
        text = chunk["text"].strip()
        excerpt = text if len(text) <= 320 else text[:317].rsplit(" ", 1)[0] + "..."
        citations.append(
            {
                "citation_number": idx,
                "chunk_id": chunk["chunk_id"],
                "source_id": chunk["source_id"],
                "source_name": chunk["source_name"],
                "source_type": chunk["source_type"],
                "category": chunk["category"],
                "chunk_index": chunk["chunk_index"],
                "total_chunks": chunk["total_chunks"],
                "trust_score": chunk["trust_score"],
                "distance": chunk["distance"],
                "excerpt": excerpt,
                "full_text": text,
            }
        )
    return citations


def _build_context_block(citations: list[dict[str, Any]]) -> str:
    blocks = []
    for c in citations:
        header = (
            f"[{c['citation_number']}] Source: {c['source_name']} "
            f"(type={c['source_type']}, chunk {c['chunk_index']}/{c['total_chunks']}, "
            f"match={c['trust_score']}%)"
        )
        blocks.append(f"{header}\n{c['full_text']}")
    return "\n\n---\n\n".join(blocks)


def _local_grounded_synthesis(question: str, citations: list[dict[str, Any]]) -> str:
    """Zero-key extractive grounded synthesis strictly citing ChromaDB chunks."""
    if not citations:
        return (
            "No matching records were found in ChromaDB for that query. "
            "Try uploading a document or adding custom notes in the My Data tab."
        )

    q_terms = {t for t in re.findall(r"[a-z0-9\-]{2,}", question.lower())}
    stop = {"what", "which", "when", "where", "how", "who", "the", "and", "for", "with", "that", "this", "from", "are", "is", "can", "you", "tell", "about", "me", "give", "show", "any", "does", "have"}
    keywords = q_terms - stop

    lines: list[str] = []
    used_sentences: set[str] = set()

    for c in citations[:4]:
        # Split chunk into crisp lines/sentences and pick the highest-overlap ones
        raw_parts = re.split(r"(?<=[.!?])\s+|\n+", c["full_text"])
        scored_parts: list[tuple[int, str]] = []
        for part in raw_parts:
            clean = part.strip(" -•\t")
            if len(clean) < 12:
                continue
            lower = clean.lower()
            overlap = sum(1 for kw in keywords if kw in lower)
            scored_parts.append((overlap, clean))

        scored_parts.sort(key=lambda x: x[0], reverse=True)
        picked = [p[1] for p in scored_parts[:2]] or [c["excerpt"]]

        summary_text = " ".join(picked)
        if len(summary_text) > 280:
            summary_text = summary_text[:277].rsplit(" ", 1)[0] + "..."
        norm_key = summary_text.lower()
        if norm_key not in used_sentences:
            used_sentences.add(norm_key)
            lines.append(f"- {summary_text} [{c['citation_number']}]")

    best_score = citations[0]["trust_score"]
    if best_score < 22.0:
        header = (
            "Low vector-match confidence across indexed sources. "
            "Closest retrieved evidence from ChromaDB:"
        )
    else:
        header = "Grounded summary from ChromaDB retrieved sources:"

    return header + "\n\n" + "\n".join(lines)


async def _call_gemini(question: str, context: str, api_key: str, model: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    prompt = f"CONTEXT SOURCES:\n{context}\n\nUSER QUESTION: {question}"
    body = {
        "system_instruction": {"parts": [{"text": GROUNDING_SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1},
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, params={"key": api_key}, json=body)
        resp.raise_for_status()
        data = resp.json()
    candidates = data.get("candidates") or []
    if not candidates:
        raise ValueError("Gemini returned no candidates.")
    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts).strip()


async def _call_openai(
    question: str, context: str, api_key: str, model: str, base_url: str
) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    body = {
        "model": model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": GROUNDING_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"CONTEXT SOURCES:\n{context}\n\nUSER QUESTION: {question}",
            },
        ],
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, headers=headers, json=body)
        resp.raise_for_status()
        data = resp.json()
    return data["choices"][0]["message"]["content"].strip()


async def _call_ollama(question: str, context: str, model: str, base_url: str) -> str:
    url = base_url.rstrip("/") + "/api/chat"
    body = {
        "model": model,
        "stream": False,
        "options": {"temperature": 0.1},
        "messages": [
            {"role": "system", "content": GROUNDING_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"CONTEXT SOURCES:\n{context}\n\nUSER QUESTION: {question}",
            },
        ],
    }
    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(url, json=body)
        resp.raise_for_status()
        data = resp.json()
    return data["message"]["content"].strip()


async def run_rag_query(
    store: VectorStore,
    question: str,
    top_k: int = 5,
    source_type: str | None = None,
    category: str | None = None,
    provider: str = "local",
    api_key: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
) -> dict[str, Any]:
    """Retrieve relevant chunks from ChromaDB and synthesize a cited answer."""
    t0 = time.perf_counter()
    retrieved = store.query(
        question=question,
        top_k=max(1, min(top_k, 10)),
        source_type=source_type,
        category=category,
    )
    citations = _build_citations(retrieved)
    context = _build_context_block(citations)

    provider_clean = (provider or "local").strip().lower()
    mode_used = "local"
    warning: str | None = None
    answer = ""

    if not citations:
        answer = _local_grounded_synthesis(question, citations)
    elif provider_clean == "gemini":
        key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
        if not key:
            warning = "No Gemini API key provided; used local ChromaDB grounded synthesis."
            answer = _local_grounded_synthesis(question, citations)
        else:
            try:
                answer = await _call_gemini(
                    question, context, key, (model or "gemini-2.5-flash").strip()
                )
                mode_used = "gemini"
            except Exception as exc:
                warning = f"Gemini request failed ({exc}); fell back to local grounded synthesis."
                answer = _local_grounded_synthesis(question, citations)
    elif provider_clean == "openai":
        key = (api_key or os.getenv("OPENAI_API_KEY") or "").strip()
        if not key:
            warning = "No OpenAI API key provided; used local ChromaDB grounded synthesis."
            answer = _local_grounded_synthesis(question, citations)
        else:
            try:
                answer = await _call_openai(
                    question,
                    context,
                    key,
                    (model or "gpt-4o-mini").strip(),
                    (base_url or "https://api.openai.com/v1").strip(),
                )
                mode_used = "openai"
            except Exception as exc:
                warning = f"OpenAI request failed ({exc}); fell back to local grounded synthesis."
                answer = _local_grounded_synthesis(question, citations)
    elif provider_clean == "ollama":
        try:
            answer = await _call_ollama(
                question,
                context,
                (model or "llama3.2").strip(),
                (base_url or "http://localhost:11434").strip(),
            )
            mode_used = "ollama"
        except Exception as exc:
            warning = f"Ollama request failed ({exc}); fell back to local grounded synthesis."
            answer = _local_grounded_synthesis(question, citations)
    else:
        answer = _local_grounded_synthesis(question, citations)

    top_trust = citations[0]["trust_score"] if citations else 0.0
    confidence = "HIGH" if top_trust >= 45 else ("MEDIUM" if top_trust >= 25 else "LOW")

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return {
        "question": question,
        "answer": answer,
        "citations": citations,
        "mode_used": mode_used,
        "confidence": confidence,
        "top_trust_score": top_trust,
        "warning": warning,
        "query_time_ms": elapsed_ms,
    }
