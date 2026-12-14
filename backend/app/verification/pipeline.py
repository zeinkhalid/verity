"""Unified VERITY verification pipeline for Corpus Q&A and Audit Any AI Draft modes."""

from __future__ import annotations

import re
import time
from typing import Optional

from app.llm.adapter import LLMError, StructuredLLMClient
from app.models import (
    AtomicClaim,
    AuditRunArtifact,
    ClaimVerdict,
    DecisionSource,
    DocumentRecord,
    EvidenceLink,
    RetrievedSpan,
    RunMode,
    VerdictLabel,
)
from app.retrieval.dual import DualCandidateSpan, DualEvidenceRetriever
from app.storage.sqlite_store import SQLiteStore
from app.verification.decomposer import (
    ClaimDecomposer,
    LLMClaimDecomposer,
    RuleBasedClaimDecomposer,
)
from app.verification.deterministic_gates import (
    compute_topic_overlap,
    evaluate_deterministic_gates,
)
from app.verification.nli import NLIScorer
from app.verification.verdict_engine import VerdictPolicyEngine

_QA_SYNTHESIS_SYSTEM_PROMPT = """You are VERITY's Corpus Q&A Synthesizer.
Answer the user's question using ONLY the provided source passages.
Rules:
1. Preserve exact numbers, units, timeframes, regions, and conditional exceptions.
2. If different documents disagree, explicitly state both positions and note the conflict.
3. Do not invent facts outside the passages. If evidence is insufficient, say so plainly.
4. Write concise, clear declarative sentences (3-6 sentences)."""

_REVIEWER_SYSTEM_PROMPT = """You are VERITY's Study Reviewer Generator.
Create a concise, exam-ready study reviewer from the provided source passages.
Rules:
1. Write 4-8 crisp, standalone declarative sentences (one key takeaway per sentence).
2. Preserve exact numbers, populations, conditions, and exceptions.
3. Cover takeaways across ALL provided sources so students see the full picture.
4. Do not invent facts outside the passages."""


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])")
_LINE_BREAK_RE = re.compile(r"\n+")
_MD_HEADING_LINE_RE = re.compile(r"^#{1,6}\s+.*$")


def _focus_chunk_to_sentences(
    cand: DualCandidateSpan,
    claim: AtomicClaim,
    doc: DocumentRecord,
    *,
    max_sentences: int = 2,
) -> list[DualCandidateSpan]:
    """Slice a retrieved chunk into exact-offset non-heading sentences ranked for the claim.

    Prevents multi-sentence chunk contamination in NLI and deterministic gates
    while strictly preserving Invariant #1 (exact char offsets in canonical_text).
    """
    base_start = cand.span.start_char
    chunk_text = doc.canonical_text[cand.span.start_char : cand.span.end_char]
    if not chunk_text:
        return [cand]

    # Walk non-empty lines inside the chunk with exact offsets, skipping markdown headings
    sentence_ranges: list[tuple[int, int]] = []
    line_cursor = 0
    for match in _LINE_BREAK_RE.finditer(chunk_text):
        line_start, line_end = line_cursor, match.start()
        line_cursor = match.end()
        _collect_line_sentences(chunk_text, base_start, line_start, line_end, sentence_ranges)
    if line_cursor < len(chunk_text):
        _collect_line_sentences(chunk_text, base_start, line_cursor, len(chunk_text), sentence_ranges)

    if not sentence_ranges:
        return [cand]

    scored: list[tuple[float, int, int, str]] = []
    for s_start, s_end in sentence_ranges:
        s_text = doc.canonical_text[s_start:s_end]
        shared, cov = compute_topic_overlap(claim.text, s_text)
        score = shared * 1.5 + cov * 3.0
        scored.append((score, s_start, s_end, s_text))

    scored.sort(key=lambda item: (-item[0], item[1]))
    top = [item for item in scored[:max_sentences] if item[0] > 0.0] or scored[:1]

    focused: list[DualCandidateSpan] = []
    for idx, (_, s_start, s_end, s_text) in enumerate(top):
        assert doc.canonical_text[s_start:s_end] == s_text
        focused.append(
            DualCandidateSpan(
                span=RetrievedSpan(
                    chunk_id=f"{cand.span.chunk_id}_s{idx}",
                    doc_id=cand.span.doc_id,
                    doc_title=cand.span.doc_title,
                    start_char=s_start,
                    end_char=s_end,
                    text=s_text,
                    section_heading=cand.span.section_heading,
                    page_num=cand.span.page_num,
                    rrf_score=cand.span.rrf_score,
                    bm25_rank=cand.span.bm25_rank,
                    dense_rank=cand.span.dense_rank,
                    dense_similarity=cand.span.dense_similarity,
                ),
                channel=cand.channel,
            )
        )
    return focused


def _collect_line_sentences(
    chunk_text: str,
    base_start: int,
    line_start: int,
    line_end: int,
    out: list[tuple[int, int]],
) -> None:
    while line_start < line_end and chunk_text[line_start].isspace():
        line_start += 1
    while line_end > line_start and chunk_text[line_end - 1].isspace():
        line_end -= 1
    if line_start >= line_end:
        return

    line_str = chunk_text[line_start:line_end]
    if _MD_HEADING_LINE_RE.fullmatch(line_str):
        return

    cursor = 0
    for brk in _SENTENCE_SPLIT_RE.finditer(line_str):
        s_start = line_start + cursor
        s_end = line_start + brk.start()
        while s_start < s_end and chunk_text[s_start].isspace():
            s_start += 1
        while s_end > s_start and chunk_text[s_end - 1].isspace():
            s_end -= 1
        if s_end - s_start >= 12:
            out.append((base_start + s_start, base_start + s_end))
        cursor = brk.end()

    s_start = line_start + cursor
    s_end = line_end
    while s_start < s_end and chunk_text[s_start].isspace():
        s_start += 1
    while s_end > s_start and chunk_text[s_end - 1].isspace():
        s_end -= 1
    if s_end - s_start >= 12:
        out.append((base_start + s_start, base_start + s_end))


class VerificationPipeline:
    """Runs claim decomposition, dual retrieval, deterministic gates, batched NLI, and 5-state verdicts."""

    def __init__(
        self,
        *,
        store: SQLiteStore,
        dual_retriever: DualEvidenceRetriever,
        nli_scorer: NLIScorer,
        verdict_engine: VerdictPolicyEngine,
        decomposer: Optional[ClaimDecomposer] = None,
        llm_client: Optional[StructuredLLMClient] = None,
        qa_model: Optional[str] = None,
        embedding_model_name: str = "",
    ) -> None:
        self.store = store
        self.dual_retriever = dual_retriever
        self.nli_scorer = nli_scorer
        self.verdict_engine = verdict_engine
        self.llm_client = llm_client
        self.qa_model = qa_model
        self.embedding_model_name = embedding_model_name
        self.fallback_decomposer = RuleBasedClaimDecomposer()
        self.decomposer: ClaimDecomposer = (
            decomposer
            if decomposer is not None
            else (
                LLMClaimDecomposer(llm=llm_client, model=qa_model)
                if llm_client is not None
                else self.fallback_decomposer
            )
        )

    def _decompose_safe(self, text: str, max_claims: int) -> list[AtomicClaim]:
        try:
            claims = self.decomposer.decompose(text, max_claims=max_claims)
            if claims:
                return claims
        except LLMError:
            pass
        return self.fallback_decomposer.decompose(text, max_claims=max_claims)

    def _verify_claims(
        self,
        *,
        workspace_id: str,
        claims: list[AtomicClaim],
        doc_ids: Optional[list[str]] = None,
        enable_counter_retrieval: bool = True,
    ) -> list[ClaimVerdict]:
        if not claims:
            return []

        doc_cache: dict[str, DocumentRecord] = {}

        def _get_doc(doc_id: str) -> Optional[DocumentRecord]:
            if doc_id not in doc_cache:
                rec = self.store.get_document(doc_id)
                if rec is not None:
                    doc_cache[doc_id] = rec
            return doc_cache.get(doc_id)

        # Stage 1: Retrieve candidate evidence spans for every claim
        claim_candidates: list[list[DualCandidateSpan]] = []
        flat_nli_pairs: list[tuple[str, str]] = []
        pair_pointers: list[tuple[int, int]] = []

        for c_idx, claim in enumerate(claims):
            if enable_counter_retrieval:
                candidates = self.dual_retriever.retrieve_for_claim(
                    workspace_id=workspace_id,
                    claim=claim,
                    support_k=5,
                    counter_k=5,
                    max_per_doc=2,
                    max_total=8,
                    doc_ids=doc_ids,
                )
            else:
                # Ablation mode: standard single-channel retrieval only
                from app.models import RetrievalChannel

                spans = self.dual_retriever.hybrid.search(
                    workspace_id=workspace_id,
                    query=claim.text,
                    top_k=6,
                    max_per_doc=2,
                    doc_ids=doc_ids,
                )
                candidates = [
                    DualCandidateSpan(span=s, channel=RetrievalChannel.SUPPORT)
                    for s in spans
                ]

            # Focus each retrieved chunk into exact-offset surgical sentences to avoid
            # multi-sentence contamination in NLI and deterministic gates.
            focused_candidates: list[DualCandidateSpan] = []
            seen_spans: set[tuple[str, int, int]] = set()
            for cand in candidates:
                doc = _get_doc(cand.span.doc_id)
                expanded = (
                    _focus_chunk_to_sentences(cand, claim, doc, max_sentences=2)
                    if doc is not None
                    else [cand]
                )
                for item in expanded:
                    key = (item.span.doc_id, item.span.start_char, item.span.end_char)
                    if key not in seen_spans:
                        seen_spans.add(key)
                        focused_candidates.append(item)

            claim_candidates.append(focused_candidates)
            for s_idx, cand in enumerate(focused_candidates):
                flat_nli_pairs.append((cand.span.text, claim.text))
                pair_pointers.append((c_idx, s_idx))

        # Stage 2: Batched local NLI cross-encoder inference across all (span, claim) pairs
        flat_scores = self.nli_scorer.score_pairs(flat_nli_pairs)
        scores_by_slot: dict[tuple[int, int], object] = {
            ptr: score for ptr, score in zip(pair_pointers, flat_scores)
        }

        # Stage 3: Deterministic gates + 5-State Verdict Engine per claim
        verdicts: list[ClaimVerdict] = []
        for c_idx, (claim, candidates) in enumerate(zip(claims, claim_candidates)):
            links: list[EvidenceLink] = []
            for s_idx, cand in enumerate(candidates):
                doc = _get_doc(cand.span.doc_id)
                if doc is None:
                    continue
                det_flags = evaluate_deterministic_gates(claim, cand.span, doc)
                links.append(
                    EvidenceLink(
                        span_id=cand.span.chunk_id,
                        doc_id=cand.span.doc_id,
                        doc_title=cand.span.doc_title,
                        start_char=cand.span.start_char,
                        end_char=cand.span.end_char,
                        verbatim_quote=cand.span.text,
                        retrieval_channel=cand.channel,
                        nli_scores=scores_by_slot[(c_idx, s_idx)],  # type: ignore[arg-type]
                        deterministic_flags=det_flags,
                    )
                )
            verdicts.append(self.verdict_engine.adjudicate_claim(claim, links))

        return verdicts

    def _build_artifact(
        self,
        *,
        mode: RunMode,
        workspace_id: str,
        input_text: str,
        synthesized_answer: Optional[str],
        verdicts: list[ClaimVerdict],
        started_at: float,
    ) -> AuditRunArtifact:
        elapsed_ms = round((time.perf_counter() - started_at) * 1000.0, 2)
        counts = {label: 0 for label in VerdictLabel}
        escalations = 0
        for v in verdicts:
            counts[v.verdict] += 1
            if v.decision_source == DecisionSource.NLI_PLUS_ESCALATION:
                escalations += 1

        total = len(verdicts)
        artifact = AuditRunArtifact(
            mode=mode,
            workspace_id=workspace_id,
            input_text=input_text,
            synthesized_answer=synthesized_answer,
            claims=verdicts,
            abstention_triggered=self.verdict_engine.should_trigger_abstention(verdicts),
            summary_metrics={
                "total_claims": total,
                "supported": counts[VerdictLabel.SUPPORTED],
                "scope_drift": counts[VerdictLabel.SCOPE_DRIFT],
                "disputed": counts[VerdictLabel.DISPUTED],
                "contradicted": counts[VerdictLabel.CONTRADICTED],
                "unsupported": counts[VerdictLabel.UNSUPPORTED],
                "escalation_count": escalations,
                "escalation_rate": round(escalations / total, 4) if total else 0.0,
                "latency_ms": elapsed_ms,
                "nli_model": self.nli_scorer.model_name,
                "embedding_model": self.embedding_model_name,
            },
        )
        return artifact

    def audit_draft(
        self,
        *,
        workspace_id: str,
        draft_text: str,
        max_claims: int = 25,
        doc_ids: Optional[list[str]] = None,
        persist: bool = True,
        enable_counter_retrieval: bool = True,
    ) -> AuditRunArtifact:
        """Audit Any AI Draft Mode: dissect pasted text claim-by-claim against the workspace corpus."""
        started = time.perf_counter()
        claims = self._decompose_safe(draft_text, max_claims=max_claims)
        verdicts = self._verify_claims(
            workspace_id=workspace_id,
            claims=claims,
            doc_ids=doc_ids,
            enable_counter_retrieval=enable_counter_retrieval,
        )
        artifact = self._build_artifact(
            mode=RunMode.DRAFT_AUDIT,
            workspace_id=workspace_id,
            input_text=draft_text,
            synthesized_answer=None,
            verdicts=verdicts,
            started_at=started,
        )
        if persist:
            self.store.save_audit_run(artifact)
        return artifact

    def _synthesize_qa_answer(
        self,
        workspace_id: str,
        question: str,
        doc_ids: Optional[list[str]] = None,
    ) -> str:
        """Generate candidate Q&A answer over top diverse spans (LLM or extractive fallback)."""
        spans = self.dual_retriever.hybrid.search(
            workspace_id=workspace_id,
            query=question,
            top_k=6,
            max_per_doc=2,
            doc_ids=doc_ids,
        )
        if not spans:
            return ""

        if self.llm_client is not None:
            context_blocks = [
                f"[Source: {s.doc_title}]\n{s.text}" for s in spans
            ]
            user_prompt = (
                f"QUESTION: {question}\n\n"
                "SOURCE PASSAGES:\n" + "\n\n".join(context_blocks)
            )
            try:
                return self.llm_client.complete_text(
                    system_prompt=_QA_SYNTHESIS_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    model=self.qa_model,
                    temperature=0.0,
                )
            except LLMError:
                pass

        # Deterministic extractive fallback when running offline without an API key
        return " ".join(s.text for s in spans[:3])

    def answer_question(
        self,
        *,
        workspace_id: str,
        question: str,
        max_claims: int = 20,
        doc_ids: Optional[list[str]] = None,
        persist: bool = True,
    ) -> AuditRunArtifact:
        """Corpus Q&A Mode: synthesize answer, then run the exact same verification pipeline."""
        started = time.perf_counter()
        answer = self._synthesize_qa_answer(workspace_id, question, doc_ids=doc_ids)
        claims = self._decompose_safe(answer, max_claims=max_claims) if answer else []
        verdicts = self._verify_claims(
            workspace_id=workspace_id,
            claims=claims,
            doc_ids=doc_ids,
        )
        artifact = self._build_artifact(
            mode=RunMode.QA,
            workspace_id=workspace_id,
            input_text=question,
            synthesized_answer=answer or None,
            verdicts=verdicts,
            started_at=started,
        )
        if persist:
            self.store.save_audit_run(artifact)
        return artifact

    def _synthesize_study_reviewer(
        self,
        workspace_id: str,
        topic: Optional[str] = None,
        doc_ids: Optional[list[str]] = None,
    ) -> str:
        """Build a cross-document study reviewer summary (LLM or deterministic extractive fallback)."""
        if topic and topic.strip():
            spans = self.dual_retriever.hybrid.search(
                workspace_id=workspace_id,
                query=topic.strip(),
                top_k=8,
                max_per_doc=2,
                doc_ids=doc_ids,
            )
            passages = [(s.doc_title, s.text) for s in spans]
        else:
            docs = self.store.list_documents(workspace_id)
            if doc_ids:
                allowed = set(doc_ids)
                docs = [d for d in docs if d.doc_id in allowed]
            passages = []
            for d in docs[:6]:
                chunks = self.store.get_document_chunks(d.doc_id)
                if chunks:
                    passages.append((d.title, chunks[0].text))

        if not passages:
            return ""

        if self.llm_client is not None:
            context_blocks = [f"[Source: {title}]\n{text}" for title, text in passages]
            focus = f"TOPIC FOCUS: {topic}\n\n" if topic else ""
            try:
                return self.llm_client.complete_text(
                    system_prompt=_REVIEWER_SYSTEM_PROMPT,
                    user_prompt=f"{focus}SOURCE PASSAGES:\n" + "\n\n".join(context_blocks),
                    model=self.qa_model,
                    temperature=0.0,
                )
            except LLMError:
                pass

        # Deterministic offline fallback: extract up to 2 crisp sentences per source
        import re

        sentence_split = re.compile(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])")
        picked: list[str] = []
        for _, text in passages:
            # Strip markdown headings before picking study bullets
            lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
            body = " ".join(lines)
            sents = [s.strip() for s in sentence_split.split(body) if len(s.strip()) >= 20]
            picked.extend(sents[:2])
        return " ".join(picked[:8])

    def generate_study_reviewer(
        self,
        *,
        workspace_id: str,
        topic: Optional[str] = None,
        max_claims: int = 12,
        doc_ids: Optional[list[str]] = None,
        persist: bool = True,
    ) -> AuditRunArtifact:
        """Auto Study Reviewer Mode: generate structured takeaways and verify every bullet."""
        started = time.perf_counter()
        reviewer_text = self._synthesize_study_reviewer(
            workspace_id, topic=topic, doc_ids=doc_ids
        )
        claims = self._decompose_safe(reviewer_text, max_claims=max_claims) if reviewer_text else []
        verdicts = self._verify_claims(
            workspace_id=workspace_id,
            claims=claims,
            doc_ids=doc_ids,
        )
        artifact = self._build_artifact(
            mode=RunMode.REVIEWER,
            workspace_id=workspace_id,
            input_text=topic or "Auto Study Reviewer (All Sources)",
            synthesized_answer=reviewer_text or None,
            verdicts=verdicts,
            started_at=started,
        )
        if persist:
            self.store.save_audit_run(artifact)
        return artifact
