"""Deep 'Little-by-Little' Guided Study Sheet & ELI5 Concept Explainer.

Designed to build genuine conceptual understanding before exam memorization:
- `generate_study_guide`: breaks a module into ordered, bite-sized lessons with
  plain-English ELI5 analogies, step-by-step deep dives, examples, memory hooks,
  and exact-offset source citations.
- `explain_concept`: breaks down any confusing term or topic at 3 instant depth
  levels (ELI5 Analogy, Step-by-Step Deep Dive, Exam-Ready Precision), strictly
  grounded in the student's uploaded readings.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from pydantic import BaseModel, Field

from app.llm.adapter import LLMError, StructuredLLMClient
from app.models import (
    ConceptCitation,
    ConceptExplainResponse,
    StudyGuideLesson,
    StudyGuideResponse,
)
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


class _LLMStudyLessonItem(BaseModel):
    title: str = Field(min_length=3)
    core_idea: str = Field(min_length=5)
    eli5_explanation: str = Field(min_length=10)
    deep_explanation: str = Field(min_length=10)
    step_by_step: list[str] = Field(min_length=2, max_length=5)
    real_world_example: str = Field(min_length=5)
    memory_hook: str = Field(min_length=5)
    watch_out: Optional[str] = None
    source_indices: list[int] = Field(default_factory=list)


class _LLMStudyGuidePayload(BaseModel):
    overview: str = Field(min_length=10)
    lessons: list[_LLMStudyLessonItem] = Field(default_factory=list)


class _LLMConceptExplainPayload(BaseModel):
    one_liner: str = Field(min_length=5)
    eli5_analogy: str = Field(min_length=10)
    step_by_step: list[str] = Field(min_length=2, max_length=6)
    deep_dive: str = Field(min_length=10)
    exam_precision: str = Field(min_length=10)
    memory_hook: str = Field(min_length=5)
    common_misconception: str = Field(min_length=5)
    source_indices: list[int] = Field(default_factory=list)


_STUDY_GUIDE_SYSTEM_PROMPT = """You are VERITY's Master University Tutor & Learning Designer.
Students told us they don't want a rushed, surface-level summary of the whole module — they want to understand each topic deeply, LITTLE BY LITTLE, starting from simple intuition and building up to exam mastery.

Build a structured, ordered sequence of bite-sized lessons strictly grounded in the numbered SOURCE SENTENCES.

RULES:
1. PROGRESSIVE ORDER: Sequence lessons logically from foundational concepts -> core mechanisms -> nuanced conditions/conflicts so a student can master one piece at a time.
2. GENUINE EXPLAIN-LIKE-I'M-5 (`eli5_explanation`): For EVERY lesson, explain the concept in 2-3 warm, crystal-clear sentences as if teaching a bright 5-year-old using an everyday analogy (like a kitchen, backpack, library, traffic, or playground). Zero intimidating jargon.
3. REAL IN-DEPTH UNDERSTANDING (`deep_explanation` + `step_by_step`): Do NOT just restate a 1-line summary. Explain HOW and WHY the mechanism works in 3-5 clear sentences, plus 3-4 numbered-style sequential steps in `step_by_step` that walk the student through it piece by piece.
4. MEMORIZATION & INTUITION: Give a concrete `real_world_example`, a sticky `memory_hook` (mnemonic, acronym, or vivid visual anchor), and a `watch_out` (common exam trap, dropped qualifier, or source disagreement).
5. STRICT SOURCE LOCK: Never invent facts, numbers, or claims outside the numbered SOURCE SENTENCES. Always cite 1-3 exact `source_indices` per lesson so the student can click to verify the exact line in their readings.
6. CLEAN PROSE: Do NOT include raw markdown symbols like `**`, `##`, or bullet prefixes inside JSON text fields."""

_EXPLAIN_CONCEPT_SYSTEM_PROMPT = """You are VERITY's Concept Simplifier & Deep-Understanding Tutor.
A student is stuck on a specific concept from their course readings and wants to truly UNDERSTAND it — starting with an 'Explain Like I'm 5' analogy, then building step-by-step to full exam precision.

Ground every fact strictly in the numbered SOURCE SENTENCES from their uploaded readings.

RULES:
1. `one_liner`: 1 plain-English sentence capturing the core essence of the concept.
2. `eli5_analogy`: 3-4 warm, vivid sentences explaining the concept as if to a 5-year-old using a concrete everyday analogy. Make the lightbulb go off immediately; avoid academic jargon here.
3. `step_by_step`: 3-5 crisp, ordered steps breaking down how the concept works little by little from start to finish.
4. `deep_dive`: 3-5 sentences explaining the deeper WHY and HOW — mechanisms, relationships, and why it matters in the bigger picture of the module.
5. `exam_precision`: 2-4 sentences giving the exact academic wording, numbers, percentages, conditions, exceptions, or source conflicts from the readings that the student must get right on an exam.
6. `memory_hook`: A catchy mnemonic, mental picture, or quick rule of thumb to remember it effortlessly.
7. `common_misconception`: The #1 mistake or confusion students make on this concept, and the clear correction.
8. `source_indices`: 1-4 exact indices from the numbered SOURCE SENTENCES that ground the explanation.
9. Never invent facts outside the provided sources. Match the student's language naturally (English or Taglish if asked in Taglish) while keeping technical terms exact. Do NOT put raw `**` or `##` markdown syntax in fields."""


def _citations_from_indices(
    indices: list[int], pool: list[_GroundedSentence], max_items: int = 4
) -> list[ConceptCitation]:
    seen: set[tuple[str, int, int]] = set()
    citations: list[ConceptCitation] = []
    for idx in indices:
        if 0 <= idx < len(pool):
            src = pool[idx]
            key = (src.doc_id, src.start_char, src.end_char)
            if key in seen:
                continue
            seen.add(key)
            citations.append(
                ConceptCitation(
                    doc_id=src.doc_id,
                    doc_title=src.doc_title,
                    start_char=src.start_char,
                    end_char=src.end_char,
                    source_quote=src.text,
                )
            )
            if len(citations) >= max_items:
                break
    return citations


def _gather_module_sentences(
    *,
    store: SQLiteStore,
    retriever: HybridRetriever,
    workspace_id: str,
    focus_query: Optional[str] = None,
    limit: int = 72,
) -> list[_GroundedSentence]:
    docs = store.list_documents(workspace_id)
    if not docs:
        return []

    if focus_query and focus_query.strip():
        hits = retriever.search(
            workspace_id=workspace_id,
            query=focus_query.strip(),
            top_k=14,
            max_per_doc=5,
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
        if pool:
            return pool[:limit]

    # Evenly stride across the full start-to-end length of every uploaded document
    per_doc: list[list[_GroundedSentence]] = []
    for summary in docs:
        doc = store.get_document(summary.doc_id)
        if doc is None:
            continue
        sents = _extract_grounded_sentences(doc)
        if sents:
            per_doc.append(sents)

    if not per_doc:
        return []

    per_doc_quota = max(6, (limit + len(per_doc) - 1) // len(per_doc))
    ordered: list[_GroundedSentence] = []
    for bucket in per_doc:
        if len(bucket) <= per_doc_quota:
            ordered.extend(bucket)
        else:
            step = (len(bucket) - 1) / max(1, per_doc_quota - 1)
            indices = sorted({int(round(i * step)) for i in range(per_doc_quota)})
            ordered.extend(bucket[i] for i in indices)

    return ordered[:limit]


def _group_sentences_into_lessons(
    pool: list[_GroundedSentence], max_lessons: int
) -> list[tuple[str, list[_GroundedSentence]]]:
    """Deterministically group sentences by heading/doc for clean offline fallback lessons."""
    groups: list[tuple[str, list[_GroundedSentence]]] = []
    bucket_map: dict[str, int] = {}

    for gs in pool:
        label = gs.heading.strip() if gs.heading else gs.doc_title
        if label not in bucket_map:
            bucket_map[label] = len(groups)
            groups.append((label, []))
        groups[bucket_map[label]][1].append(gs)

    if len(groups) == 1 and len(groups[0][1]) >= 4:
        # Split a single long untitled source into progressive chunks
        base_title, sents = groups[0]
        parts = min(max_lessons, max(2, len(sents) // 3))
        chunk_size = max(1, (len(sents) + parts - 1) // parts)
        split_groups: list[tuple[str, list[_GroundedSentence]]] = []
        for idx in range(0, len(sents), chunk_size):
            chunk = sents[idx : idx + chunk_size]
            if chunk:
                part_num = len(split_groups) + 1
                split_groups.append((f"{base_title} — Part {part_num}", chunk))
        return split_groups[:max_lessons]

    return groups[:max_lessons]


def generate_study_guide(
    *,
    store: SQLiteStore,
    retriever: HybridRetriever,
    workspace_id: str,
    topic: Optional[str] = None,
    max_lessons: int = 6,
    llm_client: Optional[StructuredLLMClient] = None,
    model: Optional[str] = None,
) -> StudyGuideResponse:
    """Generate a progressive, topic-by-topic deep study guide with ELI5 explanations."""
    pool = _gather_module_sentences(
        store=store,
        retriever=retriever,
        workspace_id=workspace_id,
        focus_query=topic,
        limit=min(90, max(48, max_lessons * 12)),
    )
    if not pool:
        return StudyGuideResponse(
            workspace_id=workspace_id,
            topic=topic,
            overview="Upload your class notes, slides, or PDFs first to generate a guided lesson walkthrough.",
            lessons=[],
            used_llm=False,
        )

    if llm_client is not None:
        numbered = "\n".join(
            f"[S{i} | {s.doc_title}{f' — {s.heading}' if s.heading else ''}] {s.text}"
            for i, s in enumerate(pool)
        )
        focus = f"FOCUS TOPIC: {topic.strip()}\n\n" if topic and topic.strip() else ""
        try:
            payload = llm_client.complete_json(
                system_prompt=_STUDY_GUIDE_SYSTEM_PROMPT,
                user_prompt=(
                    f"{focus}Create {max_lessons} progressive, in-depth 'little by little' lessons "
                    f"(fewer if the material only covers fewer distinct topics) from these source sentences:\n\n"
                    f"{numbered}"
                ),
                response_model=_LLMStudyGuidePayload,
                model=model,
                temperature=0.25,
            )
            lessons: list[StudyGuideLesson] = []
            for idx, item in enumerate(payload.lessons[:max_lessons], start=1):
                cits = _citations_from_indices(item.source_indices, pool, max_items=3)
                if not cits and pool:
                    fallback_src = pool[min(idx - 1, len(pool) - 1)]
                    cits = [
                        ConceptCitation(
                            doc_id=fallback_src.doc_id,
                            doc_title=fallback_src.doc_title,
                            start_char=fallback_src.start_char,
                            end_char=fallback_src.end_char,
                            source_quote=fallback_src.text,
                        )
                    ]
                lessons.append(
                    StudyGuideLesson(
                        lesson_number=idx,
                        title=item.title.strip(),
                        core_idea=item.core_idea.strip(),
                        eli5_explanation=item.eli5_explanation.strip(),
                        deep_explanation=item.deep_explanation.strip(),
                        step_by_step=[s.strip() for s in item.step_by_step if s.strip()],
                        real_world_example=item.real_world_example.strip(),
                        memory_hook=item.memory_hook.strip(),
                        watch_out=item.watch_out.strip() if item.watch_out else None,
                        citations=cits,
                    )
                )
            if lessons:
                return StudyGuideResponse(
                    workspace_id=workspace_id,
                    topic=topic.strip() if topic else None,
                    overview=payload.overview.strip(),
                    lessons=lessons,
                    used_llm=True,
                )
        except LLMError as exc:
            logger.warning("LLM study guide failed; using structured fallback: %s", exc)

    # Deterministic structured offline fallback (100% exact source offsets preserved)
    grouped = _group_sentences_into_lessons(pool, max_lessons=max_lessons)
    fallback_lessons: list[StudyGuideLesson] = []
    for idx, (label, sents) in enumerate(grouped, start=1):
        primary = sents[0]
        supporting = sents[:4]
        steps = [s.text for s in supporting[:3]]
        cits = [
            ConceptCitation(
                doc_id=s.doc_id,
                doc_title=s.doc_title,
                start_char=s.start_char,
                end_char=s.end_char,
                source_quote=s.text,
            )
            for s in supporting[:3]
        ]
        fallback_lessons.append(
            StudyGuideLesson(
                lesson_number=idx,
                title=label,
                core_idea=primary.text,
                eli5_explanation=(
                    f"In simple terms, think of {label} as one key building block of this module: "
                    f"{primary.text}"
                ),
                deep_explanation=" ".join(s.text for s in supporting[:3]),
                step_by_step=steps,
                real_world_example=(
                    f"When reviewing {primary.doc_title}, anchor this topic to the exact finding: "
                    f"\"{primary.text}\""
                ),
                memory_hook=f"Link '{label}' directly to its core rule: {primary.text[:140]}",
                watch_out=(
                    "Double-check exact numbers, conditions, and exceptions in the linked source passages."
                ),
                citations=cits,
            )
        )

    return StudyGuideResponse(
        workspace_id=workspace_id,
        topic=topic.strip() if topic else None,
        overview=(
            f"Broken into {len(fallback_lessons)} bite-sized lessons so you can master "
            "each topic one step at a time with direct links to your readings."
        ),
        lessons=fallback_lessons,
        used_llm=False,
    )


def explain_concept(
    *,
    store: SQLiteStore,
    retriever: HybridRetriever,
    workspace_id: str,
    concept: str,
    llm_client: Optional[StructuredLLMClient] = None,
    model: Optional[str] = None,
) -> ConceptExplainResponse:
    """Explain any concept at 3 instant depths: ELI5 Analogy, Step-by-Step Deep Dive, and Exam Precision."""
    clean_concept = concept.strip()
    pool = _gather_module_sentences(
        store=store,
        retriever=retriever,
        workspace_id=workspace_id,
        focus_query=clean_concept,
        limit=36,
    )

    # Also boost lexical overlap matches if corpus is compact
    if pool:
        q_tokens = {
            w for w in _WORD_RE.findall(clean_concept.lower())
            if w not in _STOPWORDS and len(w) > 2
        }
        if q_tokens:
            pool = sorted(
                pool,
                key=lambda s: (
                    len(q_tokens & set(_WORD_RE.findall(s.text.lower()))),
                    len(q_tokens & set(_WORD_RE.findall((s.heading or "").lower()))),
                ),
                reverse=True,
            )[:32]

    if not pool:
        return ConceptExplainResponse(
            concept=clean_concept,
            one_liner="Upload your class materials first so VERITY can explain this concept from your readings.",
            eli5_analogy="Once your notes or slides are uploaded, VERITY will translate hard topics into simple analogies grounded in your exact class readings.",
            step_by_step=["Upload your PDF, PPTX, or lecture notes in the left sidebar."],
            deep_dive="No source readings are available in this notebook yet.",
            exam_precision="No source citations available yet.",
            memory_hook="Add your sources first to unlock source-locked memory hooks.",
            common_misconception="Always study directly from your course readings so definitions match your exam.",
            citations=[],
            used_llm=False,
        )

    if llm_client is not None:
        numbered = "\n".join(
            f"[S{i} | {s.doc_title}{f' — {s.heading}' if s.heading else ''}] {s.text}"
            for i, s in enumerate(pool)
        )
        try:
            payload = llm_client.complete_json(
                system_prompt=_EXPLAIN_CONCEPT_SYSTEM_PROMPT,
                user_prompt=(
                    f"CONCEPT TO EXPLAIN: {clean_concept}\n\n"
                    f"SOURCE SENTENCES FROM STUDENT'S READINGS:\n{numbered}"
                ),
                response_model=_LLMConceptExplainPayload,
                model=model,
                temperature=0.25,
            )
            cits = _citations_from_indices(payload.source_indices, pool, max_items=4)
            if not cits:
                cits = _citations_from_indices([0, 1], pool, max_items=2)
            return ConceptExplainResponse(
                concept=clean_concept,
                one_liner=payload.one_liner.strip(),
                eli5_analogy=payload.eli5_analogy.strip(),
                step_by_step=[s.strip() for s in payload.step_by_step if s.strip()],
                deep_dive=payload.deep_dive.strip(),
                exam_precision=payload.exam_precision.strip(),
                memory_hook=payload.memory_hook.strip(),
                common_misconception=payload.common_misconception.strip(),
                citations=cits,
                used_llm=True,
            )
        except LLMError as exc:
            logger.warning("LLM concept explanation failed; using offline fallback: %s", exc)

    # Deterministic offline fallback preserving exact character offsets
    top = pool[:3]
    primary = top[0]
    cits = [
        ConceptCitation(
            doc_id=s.doc_id,
            doc_title=s.doc_title,
            start_char=s.start_char,
            end_char=s.end_char,
            source_quote=s.text,
        )
        for s in top
    ]
    return ConceptExplainResponse(
        concept=clean_concept,
        one_liner=primary.text,
        eli5_analogy=(
            f"Think of {clean_concept} in the simplest way possible: according to {primary.doc_title}, "
            f"the core rule is that {primary.text}"
        ),
        step_by_step=[s.text for s in top],
        deep_dive=" ".join(s.text for s in top),
        exam_precision=f"Exact source statement from {primary.doc_title}: \"{primary.text}\"",
        memory_hook=f"Connect '{clean_concept}' to the key anchor from {primary.doc_title}.",
        common_misconception=(
            "Students often skip qualifiers, populations, or timeframes attached to this concept — verify the highlighted source line."
        ),
        citations=cits,
        used_llm=False,
    )
