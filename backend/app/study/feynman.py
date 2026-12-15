"""Feynman 'Explain-It-Back' active-recall grader grounded in exact source offsets.

Students explain a concept from memory without looking at their notes; VERITY grades
what they nailed, what critical exam facts they forgot, and any inaccuracies —
linking every feedback point to exact (doc_id, start_char, end_char) proof spans.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from pydantic import BaseModel, Field

from app.llm.adapter import LLMError, StructuredLLMClient
from app.models import FeynmanGradeResponse, FeynmanPoint
from app.retrieval.hybrid import HybridRetriever
from app.storage.sqlite_store import SQLiteStore
from app.study.generator import _GroundedSentence, _extract_grounded_sentences

logger = logging.getLogger(__name__)

_WORD_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "of", "to",
        "in", "for", "on", "with", "at", "by", "from", "as", "that", "this",
        "it", "and", "or", "but", "if", "so", "not", "can", "will", "should",
        "about", "into", "their", "they", "them", "what", "when", "how", "why",
    }
)


class _LLMFeynmanItem(BaseModel):
    point: str = Field(min_length=3)
    correction: Optional[str] = None
    source_idx: Optional[int] = None


class _LLMFeynmanPayload(BaseModel):
    score: int = Field(ge=0, le=100)
    verdict_summary: str = Field(min_length=5)
    nailed_points: list[_LLMFeynmanItem] = Field(default_factory=list)
    missed_points: list[_LLMFeynmanItem] = Field(default_factory=list)
    inaccuracies: list[_LLMFeynmanItem] = Field(default_factory=list)
    model_answer: str = Field(min_length=10)


_FEYNMAN_SYSTEM_PROMPT = """You are VERITY's Feynman Method University Exam Grader.
A student is trying to explain a concept FROM MEMORY to test whether they are ready for their exam.
Grade the student's explanation STRICTLY against the numbered SOURCE SENTENCES from their uploaded course readings.

RULES:
1. FAIR, HONEST GRADING (`score` 0..100):
   - 85-100: Accurate core mechanism + key numbers/conditions/exceptions covered.
   - 65-84: Right core idea, but missed 1-2 important exam details, thresholds, or qualifiers.
   - 40-64: Partial understanding with major omissions or a clear misconception.
   - 0-39: Off-topic, mostly wrong, or contradicts the readings.
2. `nailed_points`: Specific ideas, mechanisms, or numbers the student recalled accurately. Link each to its proving `source_idx`.
3. `missed_points`: Critical exam facts, thresholds, conditions, or source disagreements in the readings that the student FORGOT to mention. Link each to its `source_idx`.
4. `inaccuracies`: Any statements in the student's explanation that contradict or overgeneralize the sources (include a crisp `correction` + `source_idx`). Leave empty if none.
5. `verdict_summary`: 2 encouraging, crystal-clear sentences summarizing what they mastered and the single highest-value thing to fix before exam day.
6. `model_answer`: A concise, A+ 3-5 sentence explanation grounded strictly in the sources that the student can study.
7. Never invent facts outside the provided sources. Match the student's language naturally (English or Taglish) while keeping technical terms exact."""


def _readiness_for_score(score: int) -> str:
    if score >= 85:
        return "Exam Ready"
    if score >= 65:
        return "Solid Grasp"
    if score >= 45:
        return "Gaps Detected"
    return "Needs Re-Study"


def _attach_source(
    item: _LLMFeynmanItem, pool: list[_GroundedSentence]
) -> FeynmanPoint:
    src = (
        pool[item.source_idx]
        if item.source_idx is not None and 0 <= item.source_idx < len(pool)
        else None
    )
    return FeynmanPoint(
        point=item.point.strip(),
        correction=item.correction.strip() if item.correction else None,
        source_doc_id=src.doc_id if src else None,
        source_doc_title=src.doc_title if src else None,
        start_char=src.start_char if src else None,
        end_char=src.end_char if src else None,
        source_quote=src.text if src else None,
    )


def _gather_topic_sentences(
    *,
    store: SQLiteStore,
    retriever: HybridRetriever,
    workspace_id: str,
    topic: str,
    student_explanation: str,
    limit: int = 36,
) -> list[_GroundedSentence]:
    docs = store.list_documents(workspace_id)
    if not docs:
        return []

    # Check if full workspace fits comfortably — if so, gather sentences across all docs
    full_pool: list[_GroundedSentence] = []
    total_chars = 0
    for summary in docs:
        doc = store.get_document(summary.doc_id)
        if doc is None:
            continue
        total_chars += len(doc.canonical_text)
        if total_chars <= 24000:
            full_pool.extend(_extract_grounded_sentences(doc))

    if full_pool and total_chars <= 24000:
        if len(full_pool) <= limit:
            return full_pool
        # Prioritize sentences overlapping topic/explanation + evenly strided context
        query_toks = {
            w for w in _WORD_RE.findall(f"{topic} {student_explanation}".lower())
            if w not in _STOPWORDS and len(w) > 2
        }
        ranked = sorted(
            full_pool,
            key=lambda s: len(
                query_toks & set(_WORD_RE.findall(s.text.lower()))
            ),
            reverse=True,
        )
        return ranked[:limit]

    # Larger corpus: retrieve focused chunks around topic + student explanation
    hits = retriever.search(
        workspace_id=workspace_id,
        query=f"{topic} {student_explanation[:300]}",
        top_k=12,
        max_per_doc=4,
    )
    pool: list[_GroundedSentence] = []
    seen: set[tuple[str, int, int]] = set()
    for hit in hits:
        doc = store.get_document(hit.doc_id)
        if doc is None:
            continue
        for gs in _extract_grounded_sentences(doc):
            if gs.start_char >= hit.start_char and gs.end_char <= hit.end_char:
                key = (gs.doc_id, gs.start_char, gs.end_char)
                if key not in seen:
                    seen.add(key)
                    pool.append(gs)
    return pool[:limit]


def grade_feynman_explanation(
    *,
    store: SQLiteStore,
    retriever: HybridRetriever,
    workspace_id: str,
    topic: str,
    student_explanation: str,
    llm_client: Optional[StructuredLLMClient] = None,
    model: Optional[str] = None,
) -> FeynmanGradeResponse:
    """Grade a student's from-memory explanation against their uploaded sources."""
    pool = _gather_topic_sentences(
        store=store,
        retriever=retriever,
        workspace_id=workspace_id,
        topic=topic,
        student_explanation=student_explanation,
    )
    if not pool:
        return FeynmanGradeResponse(
            topic=topic.strip(),
            score=0,
            readiness_label="Needs Sources",
            verdict_summary="Upload your class readings first so VERITY can grade your explanation against them.",
            nailed_points=[],
            missed_points=[],
            inaccuracies=[],
            model_answer="",
            used_llm=False,
        )

    if llm_client is not None:
        numbered = "\n".join(
            f"[S{i} | {s.doc_title}{f' — {s.heading}' if s.heading else ''}] {s.text}"
            for i, s in enumerate(pool)
        )
        user_prompt = (
            f"EXAM TOPIC: {topic.strip()}\n\n"
            f"STUDENT'S FROM-MEMORY EXPLANATION:\n{student_explanation.strip()}\n\n"
            f"SOURCE SENTENCES FROM STUDENT'S READINGS:\n{numbered}"
        )
        try:
            payload = llm_client.complete_json(
                system_prompt=_FEYNMAN_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_model=_LLMFeynmanPayload,
                model=model,
                temperature=0.2,
            )
            return FeynmanGradeResponse(
                topic=topic.strip(),
                score=payload.score,
                readiness_label=_readiness_for_score(payload.score),
                verdict_summary=payload.verdict_summary.strip(),
                nailed_points=[_attach_source(p, pool) for p in payload.nailed_points[:6]],
                missed_points=[_attach_source(p, pool) for p in payload.missed_points[:6]],
                inaccuracies=[_attach_source(p, pool) for p in payload.inaccuracies[:5]],
                model_answer=payload.model_answer.strip(),
                used_llm=True,
            )
        except LLMError as exc:
            logger.warning("LLM Feynman grading failed; using lexical fallback: %s", exc)

    # Deterministic offline fallback (exact source offsets preserved)
    exp_tokens = {
        w for w in _WORD_RE.findall(student_explanation.lower())
        if w not in _STOPWORDS and len(w) > 2
    }
    nailed: list[FeynmanPoint] = []
    missed: list[FeynmanPoint] = []

    for src in pool[:8]:
        src_tokens = {
            w for w in _WORD_RE.findall(src.text.lower())
            if w not in _STOPWORDS and len(w) > 2
        }
        overlap = len(exp_tokens & src_tokens) / max(1, len(src_tokens))
        pt = FeynmanPoint(
            point=src.text,
            source_doc_id=src.doc_id,
            source_doc_title=src.doc_title,
            start_char=src.start_char,
            end_char=src.end_char,
            source_quote=src.text,
        )
        if overlap >= 0.32 and len(nailed) < 4:
            nailed.append(pt)
        elif len(missed) < 4:
            missed.append(pt)

    denom = max(1, len(nailed) + len(missed))
    score = int(round((len(nailed) / denom) * 100))
    return FeynmanGradeResponse(
        topic=topic.strip(),
        score=score,
        readiness_label=_readiness_for_score(score),
        verdict_summary=(
            f"You covered {len(nailed)} of {denom} key concepts from your readings on {topic.strip()}. "
            "Review the missed lines below to sharpen your recall before exam day."
        ),
        nailed_points=nailed,
        missed_points=missed,
        inaccuracies=[],
        model_answer=" ".join(s.text for s in pool[:3]),
        used_llm=False,
    )
