"""Strict Pydantic v2 data contracts for VERITY."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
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
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    created_at: datetime = Field(default_factory=utc_now)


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


# === Phase 1 API Request / Response Contracts ===

class CreateWorkspaceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""


class IngestTextRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    source_type: SourceType = SourceType.MD
    content: str = Field(min_length=1)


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
