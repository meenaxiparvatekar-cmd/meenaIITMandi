"""ChromaDB persistent vector store and catalog synchronization."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

import chromadb

from backend.chunker import (
    chunk_text,
    serialize_delivery_for_rag,
    serialize_product_for_rag,
)
from backend.config import (
    CHROMA_DIR,
    COLLECTION_NAME,
    CUSTOM_CATALOG_PATH,
    DATA_DIR,
    SEED_CATALOG_PATH,
)


class VectorStore:
    """Manages persistent ChromaDB vectors and structured catalog sync."""

    def __init__(self) -> None:
        CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        CUSTOM_CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        self.collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    def _now_iso(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    def load_seed_data(self) -> dict[str, Any]:
        with open(SEED_CATALOG_PATH, encoding="utf-8") as f:
            return json.load(f)

    def load_custom_products(self) -> list[dict[str, Any]]:
        if not CUSTOM_CATALOG_PATH.exists():
            return []
        try:
            with open(CUSTOM_CATALOG_PATH, encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except (json.JSONDecodeError, OSError):
            return []

    def save_custom_products(self, items: list[dict[str, Any]]) -> None:
        CUSTOM_CATALOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(CUSTOM_CATALOG_PATH, "w", encoding="utf-8") as f:
            json.dump(items, f, indent=2)

    def get_full_catalog(self) -> dict[str, Any]:
        seed = self.load_seed_data()
        custom = self.load_custom_products()
        products = list(seed.get("products", [])) + custom
        return {
            "hero": seed.get("hero", {}),
            "products": products,
            "deliveries": seed.get("deliveries", []),
        }

    def seed_if_empty(self) -> int:
        if self.collection.count() == 0:
            return self.reseed_defaults()
        return 0

    def reseed_defaults(self) -> int:
        """Index (or refresh) seed catalog, deliveries, policies, and custom catalog items."""
        # Remove existing default-seeded entries while preserving user uploads/notes
        existing = self.collection.get(include=["metadatas"])
        ids_to_delete = [
            doc_id
            for doc_id, meta in zip(existing.get("ids", []), existing.get("metadatas", []))
            if meta and meta.get("source_type") in {"catalog", "delivery", "policy"}
        ]
        if ids_to_delete:
            self.collection.delete(ids=ids_to_delete)

        catalog = self.get_full_catalog()
        seed = self.load_seed_data()
        indexed = 0

        for item in catalog["products"]:
            source_id = f"catalog-{item['id']}"
            title = f"{item['brand']} — {item['name']} ({item.get('promo_code', 'OFFER')})"
            text = serialize_product_for_rag(item)
            indexed += self.ingest_text_source(
                title=title,
                text=text,
                source_type="catalog",
                category=item.get("category", "general"),
                source_id=source_id,
            )["chunks_indexed"]

        for shipment in catalog["deliveries"]:
            source_id = f"delivery-{shipment['order_id']}"
            title = f"{shipment['order_id']} — {shipment['title']}"
            text = serialize_delivery_for_rag(shipment)
            indexed += self.ingest_text_source(
                title=title,
                text=text,
                source_type="delivery",
                category="logistics",
                source_id=source_id,
            )["chunks_indexed"]

        for policy in seed.get("policies", []):
            indexed += self.ingest_text_source(
                title=policy["title"],
                text=policy["content"],
                source_type="policy",
                category=policy.get("category", "platform"),
                source_id=policy["id"],
            )["chunks_indexed"]

        return indexed

    def ingest_text_source(
        self,
        title: str,
        text: str,
        source_type: str = "note",
        category: str = "custom",
        source_id: str | None = None,
    ) -> dict[str, Any]:
        """Chunk text and upsert vectors into ChromaDB with citation metadata."""
        chunks = chunk_text(text)
        if not chunks:
            raise ValueError("Document contains no indexable text.")

        clean_title = title.strip() or "Untitled Document"
        if not source_id:
            slug = re.sub(r"[^a-z0-9]+", "-", clean_title.lower()).strip("-")[:36] or "doc"
            source_id = f"{source_type}-{slug}-{uuid.uuid4().hex[:6]}"

        # Replace prior chunks if re-indexing the same source_id
        self.delete_source(source_id, remove_custom_catalog=False)

        timestamp = self._now_iso()
        ids = [f"{source_id}::chunk_{idx}" for idx in range(len(chunks))]
        metadatas = [
            {
                "source_id": source_id,
                "source_name": clean_title,
                "source_type": source_type,
                "category": category.strip().lower() or "custom",
                "chunk_index": idx + 1,
                "total_chunks": len(chunks),
                "created_at": timestamp,
            }
            for idx in range(len(chunks))
        ]

        self.collection.upsert(ids=ids, documents=chunks, metadatas=metadatas)
        return {
            "source_id": source_id,
            "source_name": clean_title,
            "source_type": source_type,
            "category": category.strip().lower() or "custom",
            "chunks_indexed": len(chunks),
            "created_at": timestamp,
        }

    def add_catalog_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Persist a new product/offer in custom_catalog.json and index it into ChromaDB."""
        full = self.get_full_catalog()
        next_index = len(full["products"]) + 1
        item_id = f"custom-{uuid.uuid4().hex[:8]}"

        category = (payload.get("category") or "skincare").strip().lower()
        cat_labels = {
            "skincare": "Skincare",
            "color": "Color Cosmetics",
            "body": "Body & Hand",
            "fragrance": "Fragrance",
            "hair": "Haircare",
        }
        speed = (payload.get("delivery_speed") or "2day").strip().lower()
        speed_labels = {
            "sameday": "SAME-DAY",
            "2day": "2-DAY SHIP",
            "standard": "3-5 DAY",
        }
        courier_map = {
            "sameday": "SAME-DAY · LOCAL COURIER",
            "2day": "2-DAY EXPRESS · UPS",
            "standard": "3-5 DAY · STANDARD",
        }

        price = float(payload["price"])
        orig_raw = payload.get("original_price")
        orig_price = float(orig_raw) if orig_raw not in (None, "", 0) else None

        item = {
            "id": item_id,
            "index": str(next_index).zfill(2),
            "brand": payload["brand"].strip(),
            "name": payload["name"].strip(),
            "category": category,
            "category_label": cat_labels.get(category, category.title()),
            "offer_type": (payload.get("offer_type") or "discount").strip().lower(),
            "offer_badge": (payload.get("offer_badge") or "NEW OFFER").strip().upper(),
            "promo_code": (payload.get("promo_code") or "SELECTIF").strip().upper(),
            "offer_summary": (payload.get("offer_summary") or "Verified partner offer").strip(),
            "price": price,
            "original_price": orig_price,
            "delivery_speed": speed,
            "delivery_label": speed_labels.get(speed, "2-DAY SHIP"),
            "courier_window": courier_map.get(speed, "2-DAY EXPRESS"),
            "image": (payload.get("image") or "").strip(),
            "notes": (payload.get("notes") or "").strip(),
            "is_custom": True,
        }

        custom_items = self.load_custom_products()
        custom_items.append(item)
        self.save_custom_products(custom_items)

        ingest_result = self.ingest_text_source(
            title=f"{item['brand']} — {item['name']} ({item['promo_code']})",
            text=serialize_product_for_rag(item),
            source_type="catalog",
            category=item["category"],
            source_id=f"catalog-{item['id']}",
        )
        return {"item": item, "indexed": ingest_result}

    def query(
        self,
        question: str,
        top_k: int = 5,
        source_type: str | None = None,
        category: str | None = None,
    ) -> list[dict[str, Any]]:
        """Query ChromaDB and return ranked chunks with cosine trust scores."""
        total = self.collection.count()
        if total == 0:
            return []

        where_clauses: list[dict[str, Any]] = []
        if source_type and source_type != "all":
            if source_type == "custom":
                where_clauses.append({"source_type": {"$in": ["upload", "note"]}})
            else:
                where_clauses.append({"source_type": source_type})
        if category and category != "all":
            where_clauses.append({"category": category})

        where: dict[str, Any] | None = None
        if len(where_clauses) == 1:
            where = where_clauses[0]
        elif len(where_clauses) > 1:
            where = {"$and": where_clauses}

        # Fetch a wide candidate pool so exact entity/code matches are never missed
        n_fetch = min(max(top_k * 4, 24), total)
        kwargs: dict[str, Any] = {
            "query_texts": [question],
            "n_results": n_fetch,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        try:
            res = self.collection.query(**kwargs)
        except Exception:
            # Handle case where filtered subset has fewer items than n_fetch
            kwargs["n_results"] = 1
            try:
                res = self.collection.query(**kwargs)
            except Exception:
                return []

        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        ids = (res.get("ids") or [[]])[0]

        stop_words = {
            "what", "which", "when", "where", "how", "who", "the", "and", "for",
            "with", "that", "this", "from", "are", "was", "can", "you", "tell",
            "about", "give", "show", "any", "does", "have", "promo", "code", "offer",
        }
        q_tokens = {
            tok for tok in re.findall(r"[a-z0-9\-]{2,}", question.lower())
            if tok not in stop_words
        }

        results: list[dict[str, Any]] = []
        for doc_id, doc_text, meta, dist in zip(ids, docs, metas, dists):
            # Cosine distance -> similarity percentage (clamped 0..100)
            cosine_sim = max(0.0, min(1.0, 1.0 - float(dist)))
            doc_lower = (doc_text or "").lower()
            name_lower = (meta.get("source_name") or "").lower()
            exact_hits = sum(1 for t in q_tokens if t in doc_lower or t in name_lower)
            combined_score = min(1.0, cosine_sim + min(0.35, exact_hits * 0.08))
            trust_score = round(combined_score * 100.0, 1)

            results.append(
                {
                    "chunk_id": doc_id,
                    "text": doc_text,
                    "source_id": meta.get("source_id", "unknown"),
                    "source_name": meta.get("source_name", "Unknown Source"),
                    "source_type": meta.get("source_type", "unknown"),
                    "category": meta.get("category", "general"),
                    "chunk_index": meta.get("chunk_index", 1),
                    "total_chunks": meta.get("total_chunks", 1),
                    "created_at": meta.get("created_at", ""),
                    "distance": round(float(dist), 4),
                    "trust_score": trust_score,
                    "_rerank": combined_score,
                }
            )

        results.sort(key=lambda r: r["_rerank"], reverse=True)
        trimmed = results[:top_k]
        for r in trimmed:
            r.pop("_rerank", None)
        return trimmed

    def list_sources(self) -> list[dict[str, Any]]:
        """Aggregate indexed chunks into a clean list of sources."""
        data = self.collection.get(include=["documents", "metadatas"])
        grouped: dict[str, dict[str, Any]] = {}

        for doc_text, meta in zip(data.get("documents", []), data.get("metadatas", [])):
            if not meta:
                continue
            sid = meta.get("source_id", "unknown")
            if sid not in grouped:
                grouped[sid] = {
                    "source_id": sid,
                    "source_name": meta.get("source_name", sid),
                    "source_type": meta.get("source_type", "unknown"),
                    "category": meta.get("category", "general"),
                    "chunk_count": 0,
                    "created_at": meta.get("created_at", ""),
                    "preview": (doc_text or "")[:180].replace("\n", " "),
                }
            grouped[sid]["chunk_count"] += 1

        # Sort user-added content first, then catalog/deliveries/policies
        priority = {"upload": 0, "note": 1, "catalog": 2, "delivery": 3, "policy": 4}
        return sorted(
            grouped.values(),
            key=lambda s: (priority.get(s["source_type"], 5), s["source_name"].lower()),
        )

    def get_source_chunks(self, source_id: str) -> list[dict[str, Any]]:
        data = self.collection.get(
            where={"source_id": source_id},
            include=["documents", "metadatas"],
        )
        chunks = []
        for doc_id, doc_text, meta in zip(
            data.get("ids", []), data.get("documents", []), data.get("metadatas", [])
        ):
            chunks.append(
                {
                    "chunk_id": doc_id,
                    "chunk_index": meta.get("chunk_index", 1),
                    "total_chunks": meta.get("total_chunks", 1),
                    "source_name": meta.get("source_name", source_id),
                    "source_type": meta.get("source_type", "unknown"),
                    "category": meta.get("category", "general"),
                    "text": doc_text,
                }
            )
        chunks.sort(key=lambda c: c["chunk_index"])
        return chunks

    def delete_source(self, source_id: str, remove_custom_catalog: bool = True) -> int:
        existing = self.collection.get(where={"source_id": source_id}, include=[])
        ids = existing.get("ids", [])
        if ids:
            self.collection.delete(ids=ids)

        if remove_custom_catalog and source_id.startswith("catalog-custom-"):
            target_item_id = source_id.removeprefix("catalog-")
            custom_items = self.load_custom_products()
            filtered = [item for item in custom_items if item.get("id") != target_item_id]
            if len(filtered) != len(custom_items):
                for idx, item in enumerate(filtered, start=9):
                    item["index"] = str(idx).zfill(2)
                self.save_custom_products(filtered)

        return len(ids)

    def get_stats(self) -> dict[str, Any]:
        sources = self.list_sources()
        custom_count = sum(1 for s in sources if s["source_type"] in {"upload", "note"})
        return {
            "collection": COLLECTION_NAME,
            "chroma_path": str(CHROMA_DIR),
            "total_vectors": self.collection.count(),
            "total_sources": len(sources),
            "custom_sources": custom_count,
            "embedding_model": "all-MiniLM-L6-v2 (ChromaDB ONNX)",
        }
