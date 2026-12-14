"""Tests for SQLite FTS5 + embedded vector RRF retrieval and cross-document diversity."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from app.config import Settings
from app.ingestion.service import IngestionService
from app.models import WorkspaceRecord
from app.retrieval.hybrid import HybridRetriever
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import HashEmbedder


def test_hybrid_rrf_enforces_cross_document_diversity(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "verity_test.db")
    embedder = HashEmbedder(dimension=384)
    cfg = Settings(
        db_path=tmp_path / "verity_test.db",
        chunk_target_chars=120,
        chunk_max_chars=180,
        chunk_overlap_sentences=0,
    )
    ingest = IngestionService(store=store, embedder=embedder, config=cfg)
    retriever = HybridRetriever(store=store, embedder=embedder)

    ws = store.create_workspace(WorkspaceRecord(name="Policy Audit"))

    # Verbose Doc A repeating the 30-day refund window across many chunks
    doc_a = "\n\n".join(
        [
            f"Section {i}: Standard refund policy grants a 30-day refund window for every customer invoice."
            for i in range(1, 7)
        ]
    )
    # Short opposing Doc B overriding the refund window to 14 days for enterprise annual plans
    doc_b = (
        "Enterprise SLA Addendum: Annual enterprise contracts have a strict 14-day refund window, "
        "overriding the standard 30-day refund policy."
    )

    res_a = ingest.ingest_text(ws.workspace_id, "Refund Policy v2.1", doc_a)
    res_b = ingest.ingest_text(ws.workspace_id, "Enterprise SLA Addendum", doc_b)

    assert res_a.document.chunk_count >= 3
    assert res_b.document.chunk_count >= 1

    # With max_per_doc=2, Doc A cannot drown out Doc B in a top_k=4 query
    hits = retriever.search(
        ws.workspace_id,
        "What is the refund window for customers?",
        top_k=4,
        max_per_doc=2,
    )

    assert len(hits) >= 2
    counts = Counter(h.doc_id for h in hits)
    assert counts[res_a.document.doc_id] <= 2
    assert res_b.document.doc_id in counts

    # Verify every retrieved span resolves cleanly to exact offsets in canonical text
    for hit in hits:
        doc = store.get_document(hit.doc_id)
        assert doc is not None
        assert doc.canonical_text[hit.start_char : hit.end_char] == hit.text


def test_fts5_sanitization_handles_punctuation_and_operators(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "verity_fts.db")
    embedder = HashEmbedder(dimension=384)
    ingest = IngestionService(store=store, embedder=embedder)
    retriever = HybridRetriever(store=store, embedder=embedder)

    ws = store.create_workspace(WorkspaceRecord(name="RFCs"))
    ingest.ingest_text(
        ws.workspace_id,
        "RFC-019",
        "JWT access tokens must expire after 15 minutes (900 seconds) in production.",
    )

    # Query containing FTS5 special characters should never raise sqlite3.OperationalError
    hits = retriever.search(
        ws.workspace_id,
        'What is the "JWT" TTL: 15-minutes? (NOT 60m) *production*!',
        top_k=3,
        max_per_doc=2,
    )
    assert len(hits) == 1
    assert "15 minutes" in hits[0].text
