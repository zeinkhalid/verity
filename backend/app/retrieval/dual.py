"""Dual Evidence & Counter-Evidence Retriever (defeats retrieval blindness)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from app.models import AtomicClaim, RetrievalChannel, RetrievedSpan
from app.retrieval.hybrid import HybridRetriever

_STOPWORDS = frozenset(
    {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
        "of", "to", "in", "for", "on", "with", "at", "by", "from", "as",
        "that", "this", "these", "those", "it", "its", "and", "or", "but",
        "if", "then", "than", "into", "over", "under", "within", "after",
    }
)

_ANTONYM_PAIRS: dict[str, str] = {
    "increase": "decrease drop",
    "increases": "decreases drops",
    "increased": "decreased dropped",
    "improve": "degrade worsen drop",
    "improves": "degrades worsens drops",
    "improved": "degraded worsened",
    "higher": "lower",
    "lower": "higher",
    "allow": "prohibit forbid restrict",
    "allows": "prohibits forbids restricts",
    "allowed": "prohibited forbidden",
    "refundable": "non-refundable",
    "non-refundable": "refundable",
    "enabled": "disabled",
    "disabled": "enabled",
    "outperforms": "underperforms fails worse",
    "consistent": "inconsistent conflicting mixed",
    "always": "never except exception",
    "all": "only subset exception",
    "global": "regional EMEA US EU local",
}

_WORD_RE = re.compile(r"[A-Za-z0-9-]+")


@dataclass(frozen=True)
class DualCandidateSpan:
    """Candidate evidence span tagged with the retrieval channel that surfaced it."""

    span: RetrievedSpan
    channel: RetrievalChannel


def build_counter_query(claim: AtomicClaim) -> str:
    """Deterministically construct an opposing/exception-seeking query for a claim.

    Keeps the claim's core content terms (so we stay on topic) while injecting
    antonyms and contradiction/exception cues to pull opposing documents into
    the candidate pool.
    """
    words = _WORD_RE.findall(claim.text)
    core_terms: list[str] = []
    antonym_terms: list[str] = []

    for word in words:
        lower = word.lower()
        if lower in _ANTONYM_PAIRS:
            antonym_terms.append(_ANTONYM_PAIRS[lower])
        if lower not in _STOPWORDS and len(lower) >= 2:
            # Drop bare numbers from the counter query so conflicting numbers
            # (e.g., 14 days vs 30 days, 15m vs 60m) are NOT penalized by BM25
            if not lower.isdigit():
                core_terms.append(word)

    # Deduplicate preserving order
    core_unique = list(dict.fromkeys(core_terms))[:12]
    antonym_unique = list(dict.fromkeys(antonym_terms))[:4]
    conflict_cues = ["except", "exception", "override", "however", "contradicts", "not", "instead"]

    parts = [*core_unique, *antonym_unique, *conflict_cues]
    return " ".join(parts)


class DualEvidenceRetriever:
    """Runs Support + Counter-Evidence retrieval channels and merges them with diversity."""

    def __init__(self, hybrid_retriever: HybridRetriever) -> None:
        self.hybrid = hybrid_retriever

    def retrieve_for_claim(
        self,
        workspace_id: str,
        claim: AtomicClaim,
        *,
        support_k: int = 5,
        counter_k: int = 5,
        max_per_doc: int = 2,
        max_total: int = 8,
        doc_ids: Optional[list[str]] = None,
    ) -> list[DualCandidateSpan]:
        support_spans = self.hybrid.search(
            workspace_id=workspace_id,
            query=claim.text,
            top_k=support_k,
            max_per_doc=max_per_doc,
            doc_ids=doc_ids,
        )

        counter_query = build_counter_query(claim)
        counter_spans = self.hybrid.search(
            workspace_id=workspace_id,
            query=counter_query,
            top_k=counter_k,
            max_per_doc=max_per_doc,
            doc_ids=doc_ids,
        )

        seen_chunks: set[str] = set()
        merged: list[DualCandidateSpan] = []

        # Interleave support and counter hits so neither channel starves the other
        # when max_total is tight.
        s_idx = 0
        c_idx = 0
        while len(merged) < max_total and (s_idx < len(support_spans) or c_idx < len(counter_spans)):
            if s_idx < len(support_spans):
                s_span = support_spans[s_idx]
                s_idx += 1
                if s_span.chunk_id not in seen_chunks:
                    seen_chunks.add(s_span.chunk_id)
                    merged.append(
                        DualCandidateSpan(span=s_span, channel=RetrievalChannel.SUPPORT)
                    )
                    if len(merged) >= max_total:
                        break

            if c_idx < len(counter_spans):
                c_span = counter_spans[c_idx]
                c_idx += 1
                if c_span.chunk_id not in seen_chunks:
                    seen_chunks.add(c_span.chunk_id)
                    merged.append(
                        DualCandidateSpan(span=c_span, channel=RetrievalChannel.COUNTER)
                    )

        return merged
