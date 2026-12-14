"""Reciprocal Rank Fusion (BM25 + Dense) with per-document diversity enforcement."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

from app.models import RetrievedSpan
from app.storage.sqlite_store import RankedChunkHit, SQLiteStore
from app.storage.vector_store import Embedder


@dataclass
class _FusedCandidate:
    hit: RankedChunkHit
    rrf_score: float = 0.0
    bm25_rank: Optional[int] = None
    dense_rank: Optional[int] = None
    dense_similarity: Optional[float] = None


class HybridRetriever:
    """Combines SQLite FTS5 BM25 and dense cosine search via RRF.

    Enforces the Cross-Document Diversity Invariant: at most `max_per_doc`
    spans from any single document can enter the final top-k pool so a
    single verbose source cannot crowd out opposing evidence.
    """

    def __init__(
        self,
        store: SQLiteStore,
        embedder: Embedder,
        rrf_k: int = 60,
    ) -> None:
        self.store = store
        self.embedder = embedder
        self.rrf_k = rrf_k

    def search(
        self,
        workspace_id: str,
        query: str,
        *,
        top_k: int = 8,
        max_per_doc: int = 2,
        doc_ids: Optional[list[str]] = None,
    ) -> list[RetrievedSpan]:
        pool_limit = max(top_k * 4, 24)
        bm25_hits = self.store.search_bm25(
            workspace_id, query, limit=pool_limit, doc_ids=doc_ids
        )
        query_vec = self.embedder.embed_query(query)
        dense_hits = self.store.search_dense(
            workspace_id, query_vec, limit=pool_limit, doc_ids=doc_ids
        )

        fused: dict[str, _FusedCandidate] = {}

        for hit in bm25_hits:
            entry = fused.get(hit.chunk_id)
            if entry is None:
                entry = _FusedCandidate(hit=hit)
                fused[hit.chunk_id] = entry
            entry.bm25_rank = hit.rank
            entry.rrf_score += 1.0 / (self.rrf_k + hit.rank)

        for hit in dense_hits:
            entry = fused.get(hit.chunk_id)
            if entry is None:
                entry = _FusedCandidate(hit=hit)
                fused[hit.chunk_id] = entry
            entry.dense_rank = hit.rank
            entry.dense_similarity = hit.score
            entry.rrf_score += 1.0 / (self.rrf_k + hit.rank)

        ordered = sorted(
            fused.values(),
            key=lambda item: (
                -item.rrf_score,
                -(item.dense_similarity if item.dense_similarity is not None else -1.0),
                item.hit.chunk_id,
            ),
        )

        # Cross-Document Diversity Invariant: cap spans admitted per document
        per_doc_counts: dict[str, int] = defaultdict(int)
        selected: list[RetrievedSpan] = []

        for item in ordered:
            if per_doc_counts[item.hit.doc_id] >= max_per_doc:
                continue
            per_doc_counts[item.hit.doc_id] += 1
            selected.append(
                RetrievedSpan(
                    chunk_id=item.hit.chunk_id,
                    doc_id=item.hit.doc_id,
                    doc_title=item.hit.doc_title,
                    start_char=item.hit.start_char,
                    end_char=item.hit.end_char,
                    text=item.hit.text,
                    section_heading=item.hit.section_heading,
                    page_num=item.hit.page_num,
                    rrf_score=round(item.rrf_score, 6),
                    bm25_rank=item.bm25_rank,
                    dense_rank=item.dense_rank,
                    dense_similarity=(
                        round(item.dense_similarity, 6)
                        if item.dense_similarity is not None
                        else None
                    ),
                )
            )
            if len(selected) >= top_k:
                break

        return selected
