"""Tests for student workflows: Auto Study Reviewer (/reviewer), Second Brain Pinned Notes (/notes), and BIO 201 demo pack."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import HashEmbedder
from app.verification.nli import LexicalHeuristicNLIScorer


def _build_client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "student_test.db"
    cfg = Settings(db_path=db_path, embedding_backend="hash", nli_backend="heuristic")
    store = SQLiteStore(db_path)
    app = create_app(
        config=cfg,
        store=store,
        embedder=HashEmbedder(dimension=384),
        nli_scorer=LexicalHeuristicNLIScorer(),
        llm_client=None,
        auth_secret="test-secret",
    )
    client = TestClient(app)
    reg = client.post(
        "/api/auth/register",
        json={"name": "Student User", "email": "phase5@verity.test", "password": "password123"},
    )
    assert reg.status_code == 201
    client.headers["Authorization"] = f"Bearer {reg.json()['access_token']}"
    return client


def test_bio201_study_reviewer_and_pinned_notes_flow(tmp_path: Path) -> None:
    client = _build_client(tmp_path)

    # Load BIO 201 Sleep & Memory Readings pack
    load_resp = client.post("/api/demo-packs/sleep_memory_study/load")
    assert load_resp.status_code == 201
    loaded = load_resp.json()
    ws_id = loaded["workspace"]["workspace_id"]
    assert len(loaded["documents"]) == 4

    # Generate verified Auto Study Reviewer across all 4 sources
    rev_resp = client.post(
        f"/api/workspaces/{ws_id}/reviewer",
        json={"max_claims": 10},
    )
    assert rev_resp.status_code == 200
    artifact = rev_resp.json()
    assert artifact["mode"] == "reviewer"
    assert len(artifact["claims"]) >= 3

    # Every cited span in the generated study reviewer must satisfy exact char offsets
    for cv in artifact["claims"]:
        for link in [*cv["supporting_spans"], *cv["contradicting_spans"]]:
            doc = client.get(f"/api/documents/{link['doc_id']}").json()
            assert (
                doc["canonical_text"][link["start_char"] : link["end_char"]]
                == link["verbatim_quote"]
            )

    # Create, list, and delete a Second Brain Pinned Note
    first_claim = artifact["claims"][0]["claim"]
    note_resp = client.post(
        f"/api/workspaces/{ws_id}/notes",
        json={
            "title": "Exam Takeaway",
            "content": "20-min naps only work for mild fatigue, not 24h all-nighters.",
            "claim_id": first_claim["claim_id"],
            "quote": "Naps under 30 minutes showed no statistically significant recovery",
        },
    )
    assert note_resp.status_code == 201
    note_id = note_resp.json()["note_id"]

    listed = client.get(f"/api/workspaces/{ws_id}/notes").json()
    assert len(listed) == 1
    assert listed[0]["note_id"] == note_id
    assert listed[0]["title"] == "Exam Takeaway"

    del_resp = client.delete(f"/api/workspaces/{ws_id}/notes/{note_id}")
    assert del_resp.status_code == 204
    assert client.get(f"/api/workspaces/{ws_id}/notes").json() == []

    # Regression: a true fact combining two adjacent sentences from Chen & Patel
    # must verify as SUPPORTED (not falsely flagged CONTRADICTED by single-sentence splitting).
    audit_resp = client.post(
        f"/api/workspaces/{ws_id}/audit-draft",
        json={
            "draft_text": (
                "Following 24 hours of total sleep deprivation, afternoon recovery naps "
                "under 30 minutes showed no statistically significant memory recovery with p = 0.42."
            )
        },
    )
    assert audit_resp.status_code == 200
    audit_claims = audit_resp.json()["claims"]
    assert len(audit_claims) == 1
    assert audit_claims[0]["verdict"] == "SUPPORTED"
