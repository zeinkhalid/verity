"""End-to-end FastAPI tests for Phase 1 workspaces, ingestion, deduplication, and search."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import HashEmbedder


def _build_test_client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "api_test.db"
    cfg = Settings(db_path=db_path, embedding_backend="hash")
    store = SQLiteStore(db_path)
    embedder = HashEmbedder(dimension=384)
    app = create_app(config=cfg, store=store, embedder=embedder, auth_secret="test-secret")
    client = TestClient(app)
    reg = client.post(
        "/api/auth/register",
        json={"name": "Test User", "email": "phase1@verity.test", "password": "password123"},
    )
    assert reg.status_code == 201
    client.headers["Authorization"] = f"Bearer {reg.json()['access_token']}"
    return client


def test_workspace_ingest_dedupe_search_and_delete_flow(tmp_path: Path) -> None:
    client = _build_test_client(tmp_path)

    # Health check
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # Create workspace
    ws_resp = client.post(
        "/api/workspaces",
        json={"name": "Security SOPs", "description": "Policy contradiction check"},
    )
    assert ws_resp.status_code == 201
    ws_id = ws_resp.json()["workspace_id"]

    # Upload a markdown document
    md_bytes = (
        b"# Security Incident SOP\n\n"
        b"P0 security breaches require customer notification within 24 hours.\n"
        b"Low-severity incidents are logged in the weekly digest."
    )
    upload_1 = client.post(
        f"/api/workspaces/{ws_id}/documents/upload",
        files={"file": ("security_sop.md", md_bytes, "text/markdown")},
    )
    assert upload_1.status_code == 201
    body_1 = upload_1.json()
    assert body_1["duplicate"] is False
    doc_id = body_1["document"]["doc_id"]

    # Re-uploading identical content deduplicates by SHA-256
    upload_2 = client.post(
        f"/api/workspaces/{ws_id}/documents/upload",
        files={"file": ("security_sop_copy.md", md_bytes, "text/markdown")},
    )
    assert upload_2.status_code == 201
    assert upload_2.json()["duplicate"] is True
    assert upload_2.json()["document"]["doc_id"] == doc_id

    # Fetch stored document + chunks and assert exact offset invariant via API
    doc_resp = client.get(f"/api/documents/{doc_id}")
    chunks_resp = client.get(f"/api/documents/{doc_id}/chunks")
    assert doc_resp.status_code == 200
    assert chunks_resp.status_code == 200
    canonical_text = doc_resp.json()["canonical_text"]
    for chunk in chunks_resp.json():
        assert canonical_text[chunk["start_char"] : chunk["end_char"]] == chunk["text"]

    # Hybrid search finds the breach notification clause
    search_resp = client.post(
        f"/api/workspaces/{ws_id}/search",
        json={"query": "P0 breach notification window", "top_k": 5, "max_per_doc": 2},
    )
    assert search_resp.status_code == 200
    results = search_resp.json()["results"]
    assert len(results) == 1
    assert "24 hours" in results[0]["text"]

    # Delete removes document, chunks, and FTS5 index atomically
    del_resp = client.delete(f"/api/workspaces/{ws_id}/documents/{doc_id}")
    assert del_resp.status_code == 204

    post_del_search = client.post(
        f"/api/workspaces/{ws_id}/search",
        json={"query": "P0 breach notification window", "top_k": 5, "max_per_doc": 2},
    )
    assert post_del_search.status_code == 200
    assert post_del_search.json()["results"] == []
