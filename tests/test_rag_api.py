"""End-to-end verification tests for ChromaDB ingestion, RAG queries, and citations."""

import io
import unittest

from fastapi.testclient import TestClient

from backend.app import app


class TestSelectifRagApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._ctx = TestClient(app)
        cls.client = cls._ctx.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._ctx.__exit__(None, None, None)

    def test_health_and_seed_catalog(self) -> None:
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertGreaterEqual(data["vector_db"]["total_vectors"], 10)

        cat = self.client.get("/api/catalog")
        self.assertEqual(cat.status_code, 200)
        self.assertGreaterEqual(len(cat.json()["products"]), 8)

    def test_rag_query_returns_citations(self) -> None:
        resp = self.client.post(
            "/api/rag/query",
            json={"question": "What promo code works for Glossier Futuredew?", "top_k": 3},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("GLOW20", body["answer"])
        self.assertGreaterEqual(len(body["citations"]), 1)
        top_cit = body["citations"][0]
        self.assertIn("trust_score", top_cit)
        self.assertIn("excerpt", top_cit)
        self.assertIn("source_name", top_cit)

    def test_ingest_text_query_and_delete(self) -> None:
        ingest = self.client.post(
            "/api/ingest/text",
            json={
                "title": "IIT Mandi Lab Skincare Policy",
                "category": "policy",
                "text": (
                    "All custom cosmetic formulations tested in the Meena IIT Mandi lab "
                    "use promo code MANDI30 for a 30% researcher discount and 24-hour dispatch."
                ),
            },
        )
        self.assertEqual(ingest.status_code, 200)
        sid = ingest.json()["source_id"]

        try:
            rag = self.client.post(
                "/api/rag/query",
                json={
                    "question": "What is the researcher discount code for Meena IIT Mandi lab?",
                    "top_k": 3,
                    "source_type": "custom",
                },
            )
            self.assertEqual(rag.status_code, 200)
            rag_body = rag.json()
            self.assertIn("MANDI30", rag_body["answer"])
            self.assertEqual(rag_body["citations"][0]["source_id"], sid)

            inspect_resp = self.client.get(f"/api/sources/{sid}")
            self.assertEqual(inspect_resp.status_code, 200)
            self.assertEqual(len(inspect_resp.json()["chunks"]), 1)
        finally:
            del_resp = self.client.delete(f"/api/sources/{sid}")
            self.assertEqual(del_resp.status_code, 200)

    def test_ingest_csv_file(self) -> None:
        csv_bytes = (
            b"brand,product,promo_code,discount\n"
            b"Kora Organics,Noni Glow Face Oil,KORA22,22% off\n"
        )
        upload = self.client.post(
            "/api/ingest/file",
            files={"file": ("kora_offers.csv", io.BytesIO(csv_bytes), "text/csv")},
            data={"category": "skincare"},
        )
        self.assertEqual(upload.status_code, 200)
        sid = upload.json()["source_id"]
        try:
            rag = self.client.post(
                "/api/rag/query",
                json={"question": "What promo code does Kora Organics offer?", "top_k": 3},
            )
            self.assertEqual(rag.status_code, 200)
            self.assertIn("KORA22", rag.json()["answer"])
        finally:
            self.client.delete(f"/api/sources/{sid}")

    def test_mcp_streamable_http_tools(self) -> None:
        init_resp = self.client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        self.assertEqual(init_resp.status_code, 200)
        self.assertEqual(
            init_resp.json()["result"]["serverInfo"]["name"], "selectif-rag-mcp"
        )

        list_resp = self.client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        self.assertEqual(list_resp.status_code, 200)
        tool_names = [t["name"] for t in list_resp.json()["result"]["tools"]]
        self.assertIn("search", tool_names)
        self.assertIn("fetch", tool_names)
        self.assertIn("query_rag_with_citations", tool_names)

        search_resp = self.client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "search", "arguments": {"query": "Glossier GLOW20"}},
            },
        )
        self.assertEqual(search_resp.status_code, 200)
        import json as _json

        payload = _json.loads(search_resp.json()["result"]["content"][0]["text"])
        self.assertGreaterEqual(len(payload["results"]), 1)
        first_id = payload["results"][0]["id"]

        fetch_resp = self.client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "fetch", "arguments": {"id": first_id}},
            },
        )
        self.assertEqual(fetch_resp.status_code, 200)
        fetched = _json.loads(fetch_resp.json()["result"]["content"][0]["text"])
        self.assertIn("text", fetched)


if __name__ == "__main__":
    unittest.main()
