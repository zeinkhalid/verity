"""Strict Pydantic v2 data contracts for VERITY."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


class SourceType(str, Enum):
    TXT = "txt"
    MD = "md"
    PDF = "pdf"
    PPTX = "pptx"
    DOCX = "docx"
    CSV = "csv"
    AUDIO = "audio"
    VIDEO = "video"
    IMAGE = "image"
    YOUTUBE = "youtube"
    WEB = "web"


class ClaimType(str, Enum):
    FACTUAL = "factual"
    NUMERIC = "numeric"
    CAUSAL = "causal"
    NORMATIVE = "normative"


class RetrievalChannel(str, Enum):
    SUPPORT = "support"
    COUNTER = "counter"


class VerdictLabel(str, Enum):
    SUPPORTED = "SUPPORTED"
    SCOPE_DRIFT = "SCOPE_DRIFT"
    DISPUTED = "DISPUTED"
    CONTRADICTED = "CONTRADICTED"
    UNSUPPORTED = "UNSUPPORTED"


class DecisionSource(str, Enum):
    DETERMINISTIC = "deterministic"
    NLI = "nli"
    NLI_PLUS_ESCALATION = "nli_plus_escalation"


class RunMode(str, Enum):
    QA = "qa"
    DRAFT_AUDIT = "draft_audit"
    REVIEWER = "reviewer"


class WorkspaceRecord(BaseModel):
    workspace_id: str = Field(default_factory=lambda: new_id("ws"))
    owner_id: Optional[str] = None
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    created_at: datetime = Field(default_factory=utc_now)


class UserRecord(BaseModel):
    user_id: str = Field(default_factory=lambda: new_id("usr"))
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=255)
    password_hash: str
    created_at: datetime = Field(default_factory=utc_now)


class UserPublic(BaseModel):
    user_id: str
    name: str
    email: str
    created_at: datetime


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class GoogleAuthRequest(BaseModel):
    id_token: str = Field(min_length=20)


class AuthProvidersResponse(BaseModel):
    google_enabled: bool = False
    google_client_id: Optional[str] = None


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPublic


class DocumentRecord(BaseModel):
    doc_id: str = Field(default_factory=lambda: new_id("doc"))
    workspace_id: str
    title: str = Field(min_length=1, max_length=255)
    source_type: SourceType
    canonical_text: str = Field(min_length=1)
    sha256: str = Field(min_length=64, max_length=64)
    created_at: datetime = Field(default_factory=utc_now)


class DocumentSummary(BaseModel):
    doc_id: str
    workspace_id: str
    title: str
    source_type: SourceType
    sha256: str
    char_count: int
    chunk_count: int
    created_at: datetime


class SpanChunk(BaseModel):
    chunk_id: str = Field(default_factory=lambda: new_id("chk"))
    doc_id: str
    workspace_id: str
    chunk_index: int = Field(ge=0)
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    text: str = Field(min_length=1)
    section_heading: Optional[str] = None
    page_num: Optional[int] = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_offsets(self) -> "SpanChunk":
        if self.end_char <= self.start_char:
            raise ValueError("end_char must be strictly greater than start_char")
        if (self.end_char - self.start_char) != len(self.text):
            raise ValueError(
                f"Span length mismatch: end_char - start_char ({self.end_char - self.start_char}) "
                f"!= len(text) ({len(self.text)})"
            )
        return self


class AtomicClaim(BaseModel):
    claim_id: str = Field(default_factory=lambda: new_id("clm"))
    original_sentence_idx: int = Field(ge=0)
    text: str = Field(min_length=1)
    qualifiers: list[str] = Field(default_factory=list)
    claim_type: ClaimType = ClaimType.FACTUAL


class NLIScores(BaseModel):
    entailment: float = Field(ge=0.0, le=1.0)
    neutral: float = Field(ge=0.0, le=1.0)
    contradiction: float = Field(ge=0.0, le=1.0)


class DeterministicFlags(BaseModel):
    offset_verified: bool = False
    numeric_mismatch: bool = False
    unit_mismatch: bool = False
    negation_clash: bool = False
    qualifier_dropped: bool = False
    notes: list[str] = Field(default_factory=list)


class EvidenceLink(BaseModel):
    span_id: str
    doc_id: str
    doc_title: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    verbatim_quote: str = Field(min_length=1)
    retrieval_channel: RetrievalChannel = RetrievalChannel.SUPPORT
    nli_scores: Optional[NLIScores] = None
    deterministic_flags: DeterministicFlags = Field(default_factory=DeterministicFlags)


class ClaimVerdict(BaseModel):
    claim: AtomicClaim
    verdict: VerdictLabel
    confidence: float = Field(ge=0.0, le=1.0)
    decision_source: DecisionSource
    supporting_spans: list[EvidenceLink] = Field(default_factory=list)
    contradicting_spans: list[EvidenceLink] = Field(default_factory=list)
    explanation: str = ""


class AuditRunArtifact(BaseModel):
    run_id: str = Field(default_factory=lambda: new_id("run"))
    mode: RunMode
    workspace_id: str
    input_text: str
    synthesized_answer: Optional[str] = None
    claims: list[ClaimVerdict] = Field(default_factory=list)
    abstention_triggered: bool = False
    summary_metrics: dict[str, float | int | str] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class AuditDraftRequest(BaseModel):
    draft_text: str = Field(min_length=1)
    max_claims: int = Field(default=25, ge=1, le=50)
    doc_ids: Optional[list[str]] = None


class QARequest(BaseModel):
    question: str = Field(min_length=1)
    max_claims: int = Field(default=20, ge=1, le=40)
    doc_ids: Optional[list[str]] = None


class StudyReviewerRequest(BaseModel):
    topic: Optional[str] = None
    max_claims: int = Field(default=12, ge=1, le=30)
    doc_ids: Optional[list[str]] = None


class NoteRecord(BaseModel):
    note_id: str = Field(default_factory=lambda: new_id("note"))
    workspace_id: str
    title: str = Field(default="Study Note", max_length=160)
    content: str = Field(min_length=1)
    claim_id: Optional[str] = None
    doc_id: Optional[str] = None
    quote: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)


class CreateNoteRequest(BaseModel):
    title: str = Field(default="Study Note", max_length=160)
    content: str = Field(min_length=1)
    claim_id: Optional[str] = None
    doc_id: Optional[str] = None
    quote: Optional[str] = None


# === Student Study Studio (Practice Quizzes & Active-Recall Flashcards) ===


class QuizQuestion(BaseModel):
    question_id: str = Field(default_factory=lambda: new_id("q"))
    question: str = Field(min_length=5)
    options: list[str] = Field(min_length=2, max_length=6)
    correct_index: int = Field(ge=0)
    explanation: str = ""
    source_doc_id: str
    source_doc_title: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    source_quote: str = Field(min_length=1)


class QuizSet(BaseModel):
    quiz_id: str = Field(default_factory=lambda: new_id("quiz"))
    workspace_id: str
    topic: Optional[str] = None
    questions: list[QuizQuestion] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class GenerateQuizRequest(BaseModel):
    topic: Optional[str] = None
    num_questions: int = Field(default=5, ge=1, le=15)


class FlashcardRecord(BaseModel):
    card_id: str = Field(default_factory=lambda: new_id("card"))
    workspace_id: str
    front: str = Field(min_length=2)
    back: str = Field(min_length=2)
    mastered: bool = False
    repetitions: int = Field(default=0, ge=0)
    interval_days: float = Field(default=0.0, ge=0.0)
    ease_factor: float = Field(default=2.5, ge=1.3, le=3.5)
    next_review_at: Optional[datetime] = None
    source_doc_id: str
    source_doc_title: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    source_quote: str = Field(min_length=1)
    created_at: datetime = Field(default_factory=utc_now)


class GenerateFlashcardsRequest(BaseModel):
    topic: Optional[str] = None
    num_cards: int = Field(default=12, ge=1, le=50)
    coverage: Literal["standard", "full"] = "standard"


class UpdateFlashcardRequest(BaseModel):
    mastered: Optional[bool] = None
    rating: Optional[Literal["again", "hard", "good", "easy"]] = None


# === Deep "Little-by-Little" Study Guide & ELI5 Concept Explainer ===


class ConceptCitation(BaseModel):
    doc_id: str
    doc_title: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    source_quote: str = Field(min_length=1)


class StudyGuideLesson(BaseModel):
    lesson_id: str = Field(default_factory=lambda: new_id("lsn"))
    lesson_number: int = Field(ge=1)
    title: str = Field(min_length=3)
    core_idea: str = Field(min_length=5)
    eli5_explanation: str = Field(min_length=10)
    deep_explanation: str = Field(min_length=10)
    step_by_step: list[str] = Field(default_factory=list)
    real_world_example: str = Field(min_length=5)
    memory_hook: str = Field(min_length=5)
    watch_out: Optional[str] = None
    citations: list[ConceptCitation] = Field(default_factory=list)


class StudyGuideRequest(BaseModel):
    topic: Optional[str] = None
    max_lessons: int = Field(default=6, ge=2, le=12)


class StudyGuideResponse(BaseModel):
    workspace_id: str
    topic: Optional[str] = None
    overview: str
    lessons: list[StudyGuideLesson] = Field(default_factory=list)
    used_llm: bool = False


class ConceptExplainRequest(BaseModel):
    concept: str = Field(min_length=2, max_length=300)


class ConceptExplainResponse(BaseModel):
    concept: str
    one_liner: str
    eli5_analogy: str
    step_by_step: list[str] = Field(default_factory=list)
    deep_dive: str
    exam_precision: str
    memory_hook: str
    common_misconception: str
    citations: list[ConceptCitation] = Field(default_factory=list)
    used_llm: bool = False


# === Feynman "Explain-It-Back" Active Recall Grader ===


class FeynmanGradeRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=240)
    student_explanation: str = Field(min_length=15, max_length=12000)


class FeynmanPoint(BaseModel):
    point: str = Field(min_length=3)
    correction: Optional[str] = None
    source_doc_id: Optional[str] = None
    source_doc_title: Optional[str] = None
    start_char: Optional[int] = None
    end_char: Optional[int] = None
    source_quote: Optional[str] = None


class FeynmanGradeResponse(BaseModel):
    topic: str
    score: int = Field(ge=0, le=100)
    readiness_label: str
    verdict_summary: str
    nailed_points: list[FeynmanPoint] = Field(default_factory=list)
    missed_points: list[FeynmanPoint] = Field(default_factory=list)
    inaccuracies: list[FeynmanPoint] = Field(default_factory=list)
    model_answer: str
    used_llm: bool = False


# === Writing Studio (AI-Style Analyzer & Natural Voice Polisher) ===


class WritingStyleFlag(BaseModel):
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    flagged_text: str
    category: str  # "ai_cliche" | "wordy_filler" | "repetitive_opener"
    suggestion: str


class WritingMetrics(BaseModel):
    word_count: int = 0
    sentence_count: int = 0
    avg_sentence_length: float = 0.0
    burstiness_score: int = Field(ge=0, le=100)
    lexical_diversity: int = Field(ge=0, le=100)
    cliche_count: int = 0
    passive_voice_pct: float = 0.0


class WritingAnalysisResponse(BaseModel):
    naturalness_score: int = Field(ge=0, le=100)
    style_label: str
    disclaimer: str
    metrics: WritingMetrics
    flags: list[WritingStyleFlag] = Field(default_factory=list)
    tips: list[str] = Field(default_factory=list)


class AnalyzeWritingRequest(BaseModel):
    text: str = Field(min_length=10, max_length=15000)


class PolishWritingRequest(BaseModel):
    text: str = Field(min_length=10, max_length=15000)
    tone: str = Field(default="natural")  # "natural" | "academic" | "concise"


class WritingPolishResponse(BaseModel):
    tone: str
    original_text: str
    polished_text: str
    used_llm: bool
    before_analysis: WritingAnalysisResponse
    after_analysis: WritingAnalysisResponse


# === Phase 1 API Request / Response Contracts ===

class CreateWorkspaceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""


class IngestTextRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    source_type: SourceType = SourceType.MD
    content: str = Field(min_length=1)


class IngestUrlRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    title: Optional[str] = Field(default=None, max_length=255)


class IngestResponse(BaseModel):
    document: DocumentSummary
    duplicate: bool = False


class HybridSearchRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=8, ge=1, le=50)
    max_per_doc: int = Field(default=2, ge=1, le=10)
    doc_ids: Optional[list[str]] = None


class RetrievedSpan(BaseModel):
    chunk_id: str
    doc_id: str
    doc_title: str
    start_char: int
    end_char: int
    text: str
    section_heading: Optional[str] = None
    page_num: Optional[int] = None
    rrf_score: float
    bm25_rank: Optional[int] = None
    dense_rank: Optional[int] = None
    dense_similarity: Optional[float] = None


class HybridSearchResponse(BaseModel):
    workspace_id: str
    query: str
    results: list[RetrievedSpan]
