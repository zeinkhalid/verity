"""Source-locked Practice Quiz and Flashcard generator.

Every generated quiz answer and flashcard is deterministically linked to an exact
(doc_id, start_char, end_char) span inside canonical_text so students can jump
straight to the proving sentence in their uploaded PDF or lecture notes.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

from pydantic import BaseModel, Field

from app.llm.adapter import LLMError, StructuredLLMClient
from app.models import DocumentRecord, FlashcardRecord, QuizQuestion, QuizSet
from app.retrieval.hybrid import HybridRetriever
from app.storage.sqlite_store import SQLiteStore

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])")
_LINE_BREAK_RE = re.compile(r"\n+")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$")
_NUMBER_TERM_RE = re.compile(
    r"\b\d+(?:\.\d+)?(?:\s*%|\s*percent|\s*(?:minutes?|mins?|hours?|hrs?|days?|seconds?|ms|GB|MB))?\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _GroundedSentence:
    doc_id: str
    doc_title: str
    heading: Optional[str]
    start_char: int
    end_char: int
    text: str


class _LLMQuizItem(BaseModel):
    source_idx: int = Field(ge=0)
    question: str = Field(min_length=5)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3)
    explanation: str = Field(min_length=5)


class _LLMQuizPayload(BaseModel):
    questions: list[_LLMQuizItem] = Field(default_factory=list)


class _LLMFlashcardItem(BaseModel):
    source_idx: int = Field(ge=0)
    front: str = Field(min_length=3)
    back: str = Field(min_length=3)


class _LLMFlashcardsPayload(BaseModel):
    cards: list[_LLMFlashcardItem] = Field(default_factory=list)


_QUIZ_SYSTEM_PROMPT = """You are VERITY's University Exam Question Architect.
Design thoughtful, high-rigor multiple-choice exam questions strictly grounded in the numbered SOURCE SENTENCES.

RULES:
1. BLOOM'S TAXONOMY QUALITY: Prioritize conceptual understanding, cause-and-effect, boundary conditions, comparisons, and applied mini-scenarios — NEVER generate lazy fill-in-the-blank or verbatim copy-paste questions.
2. STRICT SOURCE LOCK: Every question MUST be unambiguously answerable from its cited `source_idx`. Do not invent facts outside the provided sources.
3. REALISTIC EXAM DISTRACTORS: Provide exactly 4 options (`options`) of similar length and tone with 1 clearly correct answer (`correct_index` 0..3). Craft distractors around plausible student misconceptions, swapped mechanisms, dropped qualifiers, or misread thresholds — NEVER obvious jokes or "all/none of the above".
4. TUTOR-GRADE EXPLANATION: Write a crisp 1-2 sentence `explanation` clarifying BOTH why the correct option follows from the source and why the most tempting distractor is wrong.
5. DIVERSE COVERAGE: Spread questions across different `source_idx` items and distinct concepts."""

_FLASHCARD_SYSTEM_PROMPT = """You are VERITY's Active-Recall Study Coach.
Build sharp, exam-memorable flashcards strictly grounded in the numbered SOURCE SENTENCES.

RULES:
1. CONCEPTUAL FRONT: Write a focused active-recall prompt (`front`, under 20 words) that tests WHY, HOW, WHEN, or WHAT DIFFERS — avoid vague prompts like "What does the text say about X?".
2. CRISP HIGH-YIELD BACK: Write a clear, direct `back` (1-2 sentences) preserving exact numbers, mechanisms, populations, or exceptions from the source.
3. EXACT LINKING: Cite the exact `source_idx` that proves each card.
4. BREADTH: Cover distinct concepts evenly across all provided sources."""


def _extract_grounded_sentences(doc: DocumentRecord) -> list[_GroundedSentence]:
    """Extract clean non-heading sentences from a document with exact char offsets."""
    text = doc.canonical_text
    results: list[_GroundedSentence] = []
    current_heading: Optional[str] = None

    cursor = 0
    line_ranges: list[tuple[int, int]] = []
    for m in _LINE_BREAK_RE.finditer(text):
        line_ranges.append((cursor, m.start()))
        cursor = m.end()
    if cursor < len(text):
        line_ranges.append((cursor, len(text)))

    for l_start, l_end in line_ranges:
        while l_start < l_end and text[l_start].isspace():
            l_start += 1
        while l_end > l_start and text[l_end - 1].isspace():
            l_end -= 1
        if l_start >= l_end:
            continue

        line = text[l_start:l_end]
        heading_match = _HEADING_RE.fullmatch(line)
        if heading_match:
            current_heading = heading_match.group(1).strip()
            continue

        s_cursor = 0
        for brk in _SENTENCE_SPLIT_RE.finditer(line):
            s_start = l_start + s_cursor
            s_end = l_start + brk.start()
            while s_start < s_end and text[s_start].isspace():
                s_start += 1
            while s_end > s_start and text[s_end - 1].isspace():
                s_end -= 1
            if s_end - s_start >= 24:
                sent = text[s_start:s_end]
                assert text[s_start:s_end] == sent
                results.append(
                    _GroundedSentence(
                        doc_id=doc.doc_id,
                        doc_title=doc.title,
                        heading=current_heading,
                        start_char=s_start,
                        end_char=s_end,
                        text=sent,
                    )
                )
            s_cursor = brk.end()

        s_start = l_start + s_cursor
        s_end = l_end
        while s_start < s_end and text[s_start].isspace():
            s_start += 1
        while s_end > s_start and text[s_end - 1].isspace():
            s_end -= 1
        if s_end - s_start >= 24:
            sent = text[s_start:s_end]
            assert text[s_start:s_end] == sent
            results.append(
                _GroundedSentence(
                    doc_id=doc.doc_id,
                    doc_title=doc.title,
                    heading=current_heading,
                    start_char=s_start,
                    end_char=s_end,
                    text=sent,
                )
            )

    return results


def _deterministic_shuffle_options(
    seed_text: str, correct: str, distractors: list[str]
) -> tuple[list[str], int]:
    """Place correct option at a deterministic non-constant index 0..3."""
    options = [correct, *distractors[:3]]
    digest = int.from_bytes(
        hashlib.blake2b(seed_text.encode("utf-8"), digest_size=2).digest(), "little"
    )
    target_idx = digest % len(options)
    options[0], options[target_idx] = options[target_idx], options[0]
    return options, target_idx


def _mutate_number_distractors(raw_match: str) -> list[str]:
    """Generate 3 plausible numeric exam distractors preserving the same unit."""
    m = re.match(r"(\d+(?:\.\d+)?)(.*)", raw_match.strip())
    if not m:
        return ["None of the above", "Twice the reported value", "Half the reported value"]
    val_str, suffix = m.group(1), m.group(2)
    is_float = "." in val_str
    val = float(val_str)

    candidates: list[float] = []
    if val == 0:
        candidates = [10, 25, 50]
    else:
        candidates = [val * 0.5, val * 1.5, val * 2.0, val + 10]

    out: list[str] = []
    seen = {raw_match.strip().lower()}
    for c in candidates:
        formatted = f"{c:.1f}{suffix}" if is_float else f"{max(1, int(round(c)))}{suffix}"
        if formatted.lower() not in seen:
            seen.add(formatted.lower())
            out.append(formatted)
        if len(out) == 3:
            break
    while len(out) < 3:
        out.append(f"Not specified in source ({len(out) + 1})")
    return out


class StudyGenerator:
    """Generates source-locked Practice Quizzes and Active-Recall Flashcards."""

    def __init__(
        self,
        *,
        store: SQLiteStore,
        retriever: HybridRetriever,
        llm_client: Optional[StructuredLLMClient] = None,
        model: Optional[str] = None,
    ) -> None:
        self.store = store
        self.retriever = retriever
        self.llm_client = llm_client
        self.model = model

    def _gather_pool(
        self, workspace_id: str, topic: Optional[str], limit: int = 24
    ) -> list[_GroundedSentence]:
        docs = self.store.list_documents(workspace_id)
        if not docs:
            return []

        if topic and topic.strip():
            hits = self.retriever.search(
                workspace_id=workspace_id,
                query=topic.strip(),
                top_k=10,
                max_per_doc=3,
            )
            pool: list[_GroundedSentence] = []
            seen: set[tuple[str, int, int]] = set()
            for hit in hits:
                doc = self.store.get_document(hit.doc_id)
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

        # Evenly stride across the full length of each document (start, middle, end)
        # so multi-page PDFs and slide decks are covered end-to-end.
        per_doc: list[list[_GroundedSentence]] = []
        for summary in docs:
            doc = self.store.get_document(summary.doc_id)
            if doc is not None:
                sents = _extract_grounded_sentences(doc)
                if sents:
                    per_doc.append(sents)

        if not per_doc:
            return []

        per_doc_quota = max(4, (limit + len(per_doc) - 1) // len(per_doc))
        strided_buckets: list[list[_GroundedSentence]] = []
        for bucket in per_doc:
            if len(bucket) <= per_doc_quota:
                strided_buckets.append(bucket)
            else:
                step = (len(bucket) - 1) / max(1, per_doc_quota - 1)
                indices = sorted({int(round(i * step)) for i in range(per_doc_quota)})
                strided_buckets.append([bucket[i] for i in indices])

        interleaved: list[_GroundedSentence] = []
        idx = 0
        while len(interleaved) < limit:
            added = False
            for bucket in strided_buckets:
                if idx < len(bucket):
                    interleaved.append(bucket[idx])
                    added = True
                    if len(interleaved) >= limit:
                        break
            if not added:
                break
            idx += 1
        return interleaved

    def generate_quiz(
        self,
        *,
        workspace_id: str,
        topic: Optional[str] = None,
        num_questions: int = 5,
        persist: bool = True,
    ) -> QuizSet:
        pool = self._gather_pool(workspace_id, topic, limit=min(40, max(24, num_questions * 4)))
        if not pool:
            return QuizSet(workspace_id=workspace_id, topic=topic, questions=[])

        questions: list[QuizQuestion] = []

        # Primary Path: Gemini Interactions API / Ollama structured quiz generation
        if self.llm_client is not None:
            numbered = "\n".join(
                f"[S{i} | {s.doc_title}{f' — {s.heading}' if s.heading else ''}] {s.text}"
                for i, s in enumerate(pool)
            )
            focus = f"TOPIC FOCUS: {topic}\n\n" if topic else ""
            try:
                payload = self.llm_client.complete_json(
                    system_prompt=_QUIZ_SYSTEM_PROMPT,
                    user_prompt=(
                        f"{focus}Generate {num_questions} exam multiple-choice questions "
                        f"from these source sentences:\n\n{numbered}"
                    ),
                    response_model=_LLMQuizPayload,
                    model=self.model,
                    temperature=0.25,
                )
                for item in payload.questions[:num_questions]:
                    if 0 <= item.source_idx < len(pool):
                        src = pool[item.source_idx]
                        questions.append(
                            QuizQuestion(
                                question=item.question.strip(),
                                options=[o.strip() for o in item.options],
                                correct_index=item.correct_index,
                                explanation=item.explanation.strip(),
                                source_doc_id=src.doc_id,
                                source_doc_title=src.doc_title,
                                start_char=src.start_char,
                                end_char=src.end_char,
                                source_quote=src.text,
                            )
                        )
            except LLMError as exc:
                logger.warning("LLM quiz generation failed; using offline fallback: %s", exc)
                questions = []

        # Deterministic Offline Fallback (zero API key required, 100% exact offsets)
        if not questions:
            questions = self._fallback_quiz(pool, num_questions=num_questions)

        quiz_set = QuizSet(
            workspace_id=workspace_id,
            topic=topic,
            questions=questions,
        )
        if persist and questions:
            self.store.save_quiz(quiz_set)
        return quiz_set

    def _fallback_quiz(
        self, pool: list[_GroundedSentence], num_questions: int
    ) -> list[QuizQuestion]:
        questions: list[QuizQuestion] = []
        for idx, src in enumerate(pool):
            if len(questions) >= num_questions:
                break

            num_match = _NUMBER_TERM_RE.search(src.text)
            if num_match:
                answer = num_match.group(0).strip()
                blanked = (
                    src.text[: num_match.start()]
                    + "______"
                    + src.text[num_match.end() :]
                )
                distractors = _mutate_number_distractors(answer)
                options, correct_idx = _deterministic_shuffle_options(
                    src.text, answer, distractors
                )
                q_text = f"According to {src.doc_title}, fill in the blank: {blanked}"
                explanation = f"{src.doc_title} states: \"{src.text}\""
            else:
                # Concept/statement recall question using other sentences' context as distractors
                other_docs = [s for j, s in enumerate(pool) if j != idx]
                heading_hint = src.heading or src.doc_title
                distractors = [
                    "The source states that this effect has never been observed in any setting.",
                    f"This topic is not discussed anywhere in {src.doc_title}.",
                    (
                        other_docs[0].text
                        if other_docs and other_docs[0].doc_id != src.doc_id
                        else "The exact opposite outcome was mandated in all cases."
                    ),
                ]
                options, correct_idx = _deterministic_shuffle_options(
                    src.text, src.text, distractors
                )
                q_text = f"Which statement accurately reflects {heading_hint} in {src.doc_title}?"
                explanation = f"Directly established in {src.doc_title}."

            questions.append(
                QuizQuestion(
                    question=q_text,
                    options=options,
                    correct_index=correct_idx,
                    explanation=explanation,
                    source_doc_id=src.doc_id,
                    source_doc_title=src.doc_title,
                    start_char=src.start_char,
                    end_char=src.end_char,
                    source_quote=src.text,
                )
            )
        return questions

    def generate_flashcards(
        self,
        *,
        workspace_id: str,
        topic: Optional[str] = None,
        num_cards: int = 8,
        persist: bool = True,
    ) -> list[FlashcardRecord]:
        pool = self._gather_pool(workspace_id, topic, limit=min(40, max(24, num_cards * 3)))
        if not pool:
            return []

        cards: list[FlashcardRecord] = []

        # Primary Path: Gemini Interactions API / Ollama structured flashcards
        if self.llm_client is not None:
            numbered = "\n".join(
                f"[S{i} | {s.doc_title}{f' — {s.heading}' if s.heading else ''}] {s.text}"
                for i, s in enumerate(pool)
            )
            focus = f"TOPIC FOCUS: {topic}\n\n" if topic else ""
            try:
                payload = self.llm_client.complete_json(
                    system_prompt=_FLASHCARD_SYSTEM_PROMPT,
                    user_prompt=(
                        f"{focus}Generate {num_cards} concise study flashcards "
                        f"from these source sentences:\n\n{numbered}"
                    ),
                    response_model=_LLMFlashcardsPayload,
                    model=self.model,
                    temperature=0.25,
                )
                for item in payload.cards[:num_cards]:
                    if 0 <= item.source_idx < len(pool):
                        src = pool[item.source_idx]
                        cards.append(
                            FlashcardRecord(
                                workspace_id=workspace_id,
                                front=item.front.strip(),
                                back=item.back.strip(),
                                source_doc_id=src.doc_id,
                                source_doc_title=src.doc_title,
                                start_char=src.start_char,
                                end_char=src.end_char,
                                source_quote=src.text,
                            )
                        )
            except LLMError as exc:
                logger.warning("LLM flashcard generation failed; using offline fallback: %s", exc)
                cards = []

        # Deterministic Offline Fallback
        if not cards:
            for src in pool[:num_cards]:
                label = src.heading or src.doc_title
                num_match = _NUMBER_TERM_RE.search(src.text)
                if num_match:
                    front = (
                        f"{label}: "
                        + src.text[: num_match.start()]
                        + "[ ? ]"
                        + src.text[num_match.end() :]
                    )
                    back = f"{num_match.group(0).strip()} — {src.text}"
                else:
                    words = src.text.split()
                    lead = " ".join(words[:4]).rstrip(",.;:")
                    front = f"Key takeaway on \"{lead}...\" ({label})?"
                    back = src.text

                cards.append(
                    FlashcardRecord(
                        workspace_id=workspace_id,
                        front=front,
                        back=back,
                        source_doc_id=src.doc_id,
                        source_doc_title=src.doc_title,
                        start_char=src.start_char,
                        end_char=src.end_char,
                        source_quote=src.text,
                    )
                )

        if persist and cards:
            self.store.save_flashcards(cards)
        return cards
