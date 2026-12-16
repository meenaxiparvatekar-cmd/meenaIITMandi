"""Document parsing and chunking utilities for user-supplied data."""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from backend.config import CHUNK_OVERLAP, CHUNK_SIZE


def normalize_whitespace(text: str) -> str:
    """Collapse excessive blank lines while preserving readable paragraphs."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text_from_bytes(filename: str, raw: bytes) -> str:
    """Extract clean UTF-8 text from supported file formats (.txt, .md, .csv, .json, .pdf)."""
    ext = Path(filename).suffix.lower()

    if ext in {".txt", ".md"}:
        return normalize_whitespace(raw.decode("utf-8", errors="replace"))

    if ext == ".csv":
        decoded = raw.decode("utf-8", errors="replace")
        reader = csv.DictReader(io.StringIO(decoded))
        rows: list[str] = []
        if reader.fieldnames:
            for idx, row in enumerate(reader, 1):
                pairs = [f"{k}: {v}" for k, v in row.items() if v is not None and str(v).strip()]
                if pairs:
                    rows.append(f"Row {idx} — " + " | ".join(pairs))
        else:
            raw_reader = csv.reader(io.StringIO(decoded))
            for idx, row_vals in enumerate(raw_reader, 1):
                cleaned = [c.strip() for c in row_vals if c.strip()]
                if cleaned:
                    rows.append(f"Row {idx} — " + " | ".join(cleaned))
        return normalize_whitespace("\n".join(rows))

    if ext == ".json":
        decoded = raw.decode("utf-8", errors="replace")
        data = json.loads(decoded)
        return normalize_whitespace(_flatten_json(data))

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw))
        pages: list[str] = []
        for page_num, page in enumerate(reader.pages, 1):
            page_text = (page.extract_text() or "").strip()
            if page_text:
                pages.append(f"[Page {page_num}]\n{page_text}")
        return normalize_whitespace("\n\n".join(pages))

    raise ValueError(f"Unsupported file extension '{ext}'. Allowed: .txt, .md, .csv, .json, .pdf")


def _flatten_json(data: Any, prefix: str = "") -> str:
    """Convert arbitrary JSON into readable lines for semantic embedding."""
    if isinstance(data, list):
        lines = []
        for idx, item in enumerate(data, 1):
            if isinstance(item, dict):
                parts = [f"{k}: {v}" for k, v in item.items() if v not in (None, "")]
                lines.append(f"Entry {idx} — " + " | ".join(parts))
            else:
                lines.append(f"Entry {idx}: {item}")
        return "\n".join(lines)
    if isinstance(data, dict):
        lines = []
        for k, v in data.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, (dict, list)):
                lines.append(f"{key}:\n{_flatten_json(v, key)}")
            else:
                lines.append(f"{key}: {v}")
        return "\n".join(lines)
    return str(data)


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split text into overlapping chunks preferring paragraph and sentence boundaries."""
    cleaned = normalize_whitespace(text)
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    length = len(cleaned)

    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            window = cleaned[start:end]
            split_pos = max(window.rfind("\n\n"), window.rfind(". "), window.rfind("\n"), window.rfind(" "))
            if split_pos > chunk_size // 3:
                end = start + split_pos + 1

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= length:
            break
        start = max(end - overlap, start + 1)

    return chunks


def serialize_product_for_rag(item: dict[str, Any]) -> str:
    """Format a catalog product/offer dictionary into an informative document for ChromaDB."""
    price_str = f"${float(item['price']):.2f}"
    orig_str = f" (regularly ${float(item['original_price']):.2f})" if item.get("original_price") else ""
    return (
        f"Brand: {item.get('brand', 'Unknown')} | Product: {item.get('name', 'Unnamed')} | "
        f"Category: {item.get('category_label', item.get('category', 'General'))}\n"
        f"Active Offer: {item.get('offer_badge', '')} — {item.get('offer_summary', '')} | "
        f"Promo Code: {item.get('promo_code', 'NONE')}\n"
        f"Price: {price_str}{orig_str} | Delivery: {item.get('courier_window', item.get('delivery_label', ''))}\n"
        f"Details: {item.get('notes', '')}"
    ).strip()


def serialize_delivery_for_rag(shipment: dict[str, Any]) -> str:
    """Format a live delivery shipment record into an indexable RAG document."""
    logs = " ; ".join(shipment.get("logs", []))
    return (
        f"Order ID: {shipment.get('order_id')} | Item: {shipment.get('title')} | "
        f"Status: {shipment.get('status')} (Step {shipment.get('step')}/{shipment.get('total_steps')})\n"
        f"ETA & Carrier: {shipment.get('eta')}\n"
        f"Courier Milestones: {logs}"
    ).strip()
