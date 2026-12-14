"""5-State Verdict & Abstention Policy Engine with Bounded Ambiguity Escalation.

Enforces Hard Invariants:
- Invariant #1: Unverified character-offset spans are discarded prior to scoring.
- Invariant #2: Bounded LLM escalator can NEVER override hard deterministic failures.
- Invariant #4: Simultaneous cross-document support + contradiction => DISPUTED.
- Invariant #5: Abstention triggers when unverified/contradicted ratio > threshold.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from pydantic import BaseModel, Field

from app.llm.adapter import LLMError, StructuredLLMClient
from app.models import (
    AtomicClaim,
    ClaimVerdict,
    DecisionSource,
    EvidenceLink,
    VerdictLabel,
)
from app.verification.deterministic_gates import compute_topic_overlap


@dataclass(frozen=True)
class VerdictThresholds:
    """Calibrated decision thresholds (tuned via Phase 4 CLI ablation benchmark)."""

    entail_threshold: float = 0.65
    contra_threshold: float = 0.70
    ambiguity_low: float = 0.35
    ambiguity_high: float = 0.65
    relevance_floor: float = 0.30
    min_contra_shared_tokens: int = 2
    min_contra_coverage: float = 0.25
    abstention_unverified_ratio: float = 0.50


class _EscalationPayload(BaseModel):
    verdict: VerdictLabel
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str = Field(min_length=1)


_ESCALATION_SYSTEM_PROMPT = """You are VERITY's Bounded Ambiguity Adjudicator.
You are ONLY called when our local NLI cross-encoder scored a claim in the ambiguous middle band.

Classify the atomic claim strictly against the provided verbatim evidence spans into ONE of:
- SUPPORTED: Evidence spans fully establish the claim including its numbers, scope, and qualifiers.
- SCOPE_DRIFT: Evidence supports the core fact, but the claim drops a timeframe, region, severity, cohort, or conditional exception.
- DISPUTED: At least one source document clearly supports the claim while a DIFFERENT source document clearly contradicts it.
- CONTRADICTED: Evidence directly refutes the claim (opposite polarity, conflicting numbers/units, or superseded requirement).
- UNSUPPORTED: Evidence does not contain enough information to establish or refute the claim.

Never rely on outside world knowledge. Rely ONLY on the provided spans."""


class BoundedAmbiguityEscalator:
    """Strictly isolated structured adjudicator invoked only on middle-band NLI cases."""

    def __init__(self, llm: StructuredLLMClient, model: str | None = None) -> None:
        self.llm = llm
        self.model = model

    def adjudicate(
        self,
        claim: AtomicClaim,
        evidence_links: list[EvidenceLink],
    ) -> _EscalationPayload:
        span_blocks = []
        for idx, link in enumerate(evidence_links[:6], start=1):
            nli = link.nli_scores
            nli_str = (
                f"entail={nli.entailment:.2f}, neutral={nli.neutral:.2f}, contra={nli.contradiction:.2f}"
                if nli
                else "n/a"
            )
            flag_notes = "; ".join(link.deterministic_flags.notes) or "none"
            span_blocks.append(
                f"[Span {idx} | Doc: {link.doc_title} ({link.doc_id}) | NLI: {nli_str} | DetFlags: {flag_notes}]\n"
                f'"{link.verbatim_quote}"'
            )

        user_prompt = (
            f"ATOMIC CLAIM: {claim.text}\n"
            f"QUALIFIERS: {claim.qualifiers}\n\n"
            "VERBATIM EVIDENCE SPANS:\n" + "\n\n".join(span_blocks)
        )
        return self.llm.complete_json(
            system_prompt=_ESCALATION_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_EscalationPayload,
            model=self.model,
            temperature=0.0,
        )


def _has_hard_contradiction_flag(link: EvidenceLink) -> bool:
    f = link.deterministic_flags
    return f.numeric_mismatch or f.unit_mismatch or f.negation_clash


def _is_topically_relevant(
    claim_text: str,
    link: EvidenceLink,
    thresholds: VerdictThresholds,
) -> bool:
    shared, coverage = compute_topic_overlap(claim_text, link.verbatim_quote)
    # Handle ultra-short 1-word claims cleanly (coverage == 1.0 when the single word matches)
    if shared == 0 or coverage < thresholds.min_contra_coverage:
        return False
    if shared < thresholds.min_contra_shared_tokens and coverage < 1.0:
        return False
    if link.nli_scores is None:
        return True
    return (link.nli_scores.entailment + link.nli_scores.contradiction) >= thresholds.relevance_floor


class VerdictPolicyEngine:
    """Applies VERITY's 5-state verdict policy and hard invariants to scored evidence links."""

    def __init__(
        self,
        thresholds: VerdictThresholds | None = None,
        escalator: Optional[BoundedAmbiguityEscalator] = None,
        enable_deterministic_gates: bool = True,
        enable_escalation: bool = True,
    ) -> None:
        self.thresholds = thresholds or VerdictThresholds()
        self.escalator = escalator
        self.enable_deterministic_gates = enable_deterministic_gates
        self.enable_escalation = enable_escalation

    def adjudicate_claim(
        self,
        claim: AtomicClaim,
        candidate_links: list[EvidenceLink],
    ) -> ClaimVerdict:
        # Invariant #1: Discard any link whose verbatim quote failed exact char-offset verification
        valid_links = [
            link for link in candidate_links if link.deterministic_flags.offset_verified
        ]

        if not valid_links:
            return ClaimVerdict(
                claim=claim,
                verdict=VerdictLabel.UNSUPPORTED,
                confidence=0.90,
                decision_source=DecisionSource.DETERMINISTIC,
                supporting_spans=[],
                contradicting_spans=[],
                explanation="No verified verbatim source spans matched this claim in the corpus.",
            )

        clean_supports: list[EvidenceLink] = []
        scope_drifted_supports: list[EvidenceLink] = []
        strong_contras: list[EvidenceLink] = []
        det_triggered = False

        for link in valid_links:
            scores = link.nli_scores
            p_ent = scores.entailment if scores else 0.0
            p_con = scores.contradiction if scores else 0.0
            topical = _is_topically_relevant(claim.text, link, self.thresholds)
            hard_det_contra = (
                self.enable_deterministic_gates
                and _has_hard_contradiction_flag(link)
                and topical
            )
            qual_dropped = (
                self.enable_deterministic_gates and link.deterministic_flags.qualifier_dropped
            )

            if hard_det_contra:
                det_triggered = True
                strong_contras.append(link)
                continue

            if p_con >= self.thresholds.contra_threshold and topical:
                strong_contras.append(link)
                continue

            if p_ent >= self.thresholds.entail_threshold and topical:
                if qual_dropped:
                    det_triggered = True
                    scope_drifted_supports.append(link)
                else:
                    clean_supports.append(link)

        # Sort evidence spans by strength
        clean_supports.sort(
            key=lambda x: x.nli_scores.entailment if x.nli_scores else 0.0,
            reverse=True,
        )
        scope_drifted_supports.sort(
            key=lambda x: x.nli_scores.entailment if x.nli_scores else 0.0,
            reverse=True,
        )
        strong_contras.sort(
            key=lambda x: (
                1 if _has_hard_contradiction_flag(x) else 0,
                x.nli_scores.contradiction if x.nli_scores else 0.0,
            ),
            reverse=True,
        )

        # Per-document stance resolution: if a document has a strong supporting sentence
        # (e.g., exact clause for refresh tokens or P0 breaches), ignore weaker/sibling-clause
        # contradictions from other sentences inside the SAME document (e.g., access tokens or P2).
        entailing_doc_ids = {
            s.doc_id
            for s in (*clean_supports, *scope_drifted_supports)
            if (s.nli_scores.entailment if s.nli_scores else 0.0) >= self.thresholds.entail_threshold
        }
        strong_contras = [
            c
            for c in strong_contras
            if c.doc_id not in entailing_doc_ids
        ]

        all_supports = [*clean_supports, *scope_drifted_supports]
        support_docs = {s.doc_id for s in all_supports}
        contra_docs = {c.doc_id for c in strong_contras}

        # Invariant #4: Simultaneous cross-document support + contradiction => DISPUTED
        if all_supports and strong_contras and (support_docs != contra_docs or len(support_docs | contra_docs) >= 2):
            cross_doc_contras = [c for c in strong_contras if c.doc_id not in support_docs] or strong_contras
            top_ent = all_supports[0].nli_scores.entailment if all_supports[0].nli_scores else 0.75
            top_con = cross_doc_contras[0].nli_scores.contradiction if cross_doc_contras[0].nli_scores else 0.75
            return ClaimVerdict(
                claim=claim,
                verdict=VerdictLabel.DISPUTED,
                confidence=round(min(0.99, max(top_ent, top_con)), 4),
                decision_source=(
                    DecisionSource.DETERMINISTIC if det_triggered else DecisionSource.NLI
                ),
                supporting_spans=all_supports[:3],
                contradicting_spans=cross_doc_contras[:3],
                explanation=(
                    f"Corpus conflict: '{all_supports[0].doc_title}' supports this claim while "
                    f"'{cross_doc_contras[0].doc_title}' contradicts it."
                ),
            )

        # Direct Contradiction (same-doc refutation or uncontested contradiction)
        if strong_contras:
            top_c = strong_contras[0]
            has_det = _has_hard_contradiction_flag(top_c) and self.enable_deterministic_gates
            conf = (
                max(0.85, top_c.nli_scores.contradiction if top_c.nli_scores else 0.85)
                if has_det
                else (top_c.nli_scores.contradiction if top_c.nli_scores else 0.75)
            )
            det_note = " ".join(top_c.deterministic_flags.notes) if has_det else ""
            return ClaimVerdict(
                claim=claim,
                verdict=VerdictLabel.CONTRADICTED,
                confidence=round(min(0.99, conf), 4),
                decision_source=(
                    DecisionSource.DETERMINISTIC if has_det else DecisionSource.NLI
                ),
                supporting_spans=[],
                contradicting_spans=strong_contras[:3],
                explanation=(
                    f"Contradicted by '{top_c.doc_title}'. {det_note}".strip()
                ),
            )

        # Clean Support
        if clean_supports:
            top_s = clean_supports[0]
            conf = top_s.nli_scores.entailment if top_s.nli_scores else 0.80
            return ClaimVerdict(
                claim=claim,
                verdict=VerdictLabel.SUPPORTED,
                confidence=round(min(0.99, conf), 4),
                decision_source=DecisionSource.NLI,
                supporting_spans=clean_supports[:3],
                contradicting_spans=[],
                explanation=f"Supported by verified verbatim evidence in '{top_s.doc_title}'.",
            )

        # Scope Drift (core fact entailed, but restricting qualifier/timeframe/cohort dropped)
        if scope_drifted_supports:
            top_sd = scope_drifted_supports[0]
            conf = top_sd.nli_scores.entailment if top_sd.nli_scores else 0.75
            notes = " ".join(top_sd.deterministic_flags.notes)
            return ClaimVerdict(
                claim=claim,
                verdict=VerdictLabel.SCOPE_DRIFT,
                confidence=round(min(0.99, conf), 4),
                decision_source=DecisionSource.DETERMINISTIC,
                supporting_spans=scope_drifted_supports[:3],
                contradicting_spans=[],
                explanation=f"Core fact appears in '{top_sd.doc_title}', but qualifiers were dropped. {notes}".strip(),
            )

        # Bounded Ambiguity Escalation (strictly middle-band NLI scores only)
        max_signal = max(
            (
                max(link.nli_scores.entailment, link.nli_scores.contradiction)
                for link in valid_links
                if link.nli_scores is not None
            ),
            default=0.0,
        )
        in_ambiguity_band = (
            self.thresholds.ambiguity_low <= max_signal < self.thresholds.ambiguity_high
        )

        if self.enable_escalation and self.escalator is not None and in_ambiguity_band:
            try:
                esc = self.escalator.adjudicate(claim, valid_links)
                verdict = esc.verdict
                explanation = esc.explanation

                # Invariant #2 (Non-Override Invariant): LLM adjudicator CANNOT override
                # hard deterministic failures on relevant spans!
                any_hard_contra = self.enable_deterministic_gates and any(
                    _has_hard_contradiction_flag(link) for link in valid_links
                )
                any_qual_drop = self.enable_deterministic_gates and any(
                    link.deterministic_flags.qualifier_dropped for link in valid_links
                )

                if any_hard_contra and verdict in {VerdictLabel.SUPPORTED, VerdictLabel.SCOPE_DRIFT}:
                    verdict = VerdictLabel.CONTRADICTED
                    explanation = (
                        "[Non-Override Gate] Escalator proposed support, blocked by deterministic "
                        f"numeric/unit/negation mismatch. {explanation}"
                    )
                elif any_qual_drop and verdict == VerdictLabel.SUPPORTED:
                    verdict = VerdictLabel.SCOPE_DRIFT
                    explanation = (
                        "[Non-Override Gate] Escalator proposed SUPPORTED, downgraded to SCOPE_DRIFT "
                        f"due to dropped qualifier. {explanation}"
                    )

                sup_links = (
                    valid_links[:2]
                    if verdict in {VerdictLabel.SUPPORTED, VerdictLabel.SCOPE_DRIFT, VerdictLabel.DISPUTED}
                    else []
                )
                con_links = (
                    valid_links[:2]
                    if verdict in {VerdictLabel.CONTRADICTED, VerdictLabel.DISPUTED}
                    else []
                )
                return ClaimVerdict(
                    claim=claim,
                    verdict=verdict,
                    confidence=round(esc.confidence, 4),
                    decision_source=DecisionSource.NLI_PLUS_ESCALATION,
                    supporting_spans=sup_links,
                    contradicting_spans=con_links,
                    explanation=explanation,
                )
            except LLMError:
                # Fail closed to UNSUPPORTED if escalation call errors
                pass

        # Default fallback: Unsupported
        return ClaimVerdict(
            claim=claim,
            verdict=VerdictLabel.UNSUPPORTED,
            confidence=round(max(0.50, 1.0 - max_signal), 4),
            decision_source=DecisionSource.NLI,
            supporting_spans=[],
            contradicting_spans=[],
            explanation="Insufficient evidence in the corpus to establish or refute this claim.",
        )

    def should_trigger_abstention(self, verdicts: list[ClaimVerdict]) -> bool:
        """Invariant #5: Trigger abstention warning when unverified/contradicted ratio exceeds threshold."""
        if not verdicts:
            return True
        bad = sum(
            1
            for v in verdicts
            if v.verdict in {VerdictLabel.UNSUPPORTED, VerdictLabel.CONTRADICTED}
        )
        return (bad / len(verdicts)) > self.thresholds.abstention_unverified_ratio
