"""Qualifier-preserving atomic claim decomposition (LLM-backed + deterministic fallback)."""

from __future__ import annotations

import re
from typing import Protocol

from pydantic import BaseModel, Field

from app.llm.adapter import StructuredLLMClient
from app.models import AtomicClaim, ClaimType

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])")
_COMPOUND_SPLIT_RE = re.compile(r";\s+|,\s+(?:and|while|whereas|but)\s+(?=[A-Za-z0-9])")

_QUALIFIER_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:unless|except(?:\s+for|\s+when)?|provided\s+that|if)\s+[^,.;]+", re.IGNORECASE),
    re.compile(r"\b(?:only\s+(?:for|in|on|during|when))\s+[^,.;]+", re.IGNORECASE),
    re.compile(r"\b(?:in|during|for)\s+(?:Q[1-4]\s*\d{4}|\d{4}|EMEA|APAC|US|EU|production|staging|in\s+vitro|clinical\s+trials?)\b[^,.;]*", re.IGNORECASE),
    re.compile(r"\bfor\s+(?:annual\s+enterprise|enterprise|standard|paid|free|P0|P1|high-severity)\b[^,.;]*", re.IGNORECASE),
)

_NUMERIC_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:%|percent|ms|s|sec|seconds?|m|min|minutes?|h|hr|hours?|days?|weeks?|months?|years?|MB|GB|KB)?\b", re.IGNORECASE)
_CAUSAL_RE = re.compile(r"\b(?:causes?|leads?\s+to|results?\s+in|improves?|reduces?|increases?|decreases?|degrades?|prevents?|cuts?)\b", re.IGNORECASE)
_NORMATIVE_RE = re.compile(r"\b(?:must|shall|should|required|mandatory|prohibited|forbidden|may\s+not|cannot)\b", re.IGNORECASE)


class _DecomposedClaimItem(BaseModel):
    original_sentence_idx: int = Field(ge=0)
    text: str = Field(min_length=1)
    qualifiers: list[str] = Field(default_factory=list)
    claim_type: ClaimType = ClaimType.FACTUAL


class _DecomposedClaimsPayload(BaseModel):
    claims: list[_DecomposedClaimItem] = Field(default_factory=list)


class ClaimDecomposer(Protocol):
    def decompose(self, text: str, *, max_claims: int = 25) -> list[AtomicClaim]: ...


def extract_qualifiers(text: str) -> list[str]:
    """Deterministically extract conditional, temporal, and scope qualifiers from a claim."""
    found: list[str] = []
    seen: set[str] = set()
    for pattern in _QUALIFIER_PATTERNS:
        for match in pattern.finditer(text):
            phrase = match.group(0).strip(" .,;:")
            key = phrase.lower()
            if phrase and key not in seen:
                seen.add(key)
                found.append(phrase)
    return found


def classify_claim_type(text: str) -> ClaimType:
    if _NORMATIVE_RE.search(text):
        return ClaimType.NORMATIVE
    if _NUMERIC_RE.search(text) and re.search(r"\d", text):
        return ClaimType.NUMERIC
    if _CAUSAL_RE.search(text):
        return ClaimType.CAUSAL
    return ClaimType.FACTUAL


class RuleBasedClaimDecomposer:
    """Deterministic zero-LLM claim decomposer that preserves conditional qualifiers."""

    def decompose(self, text: str, *, max_claims: int = 25) -> list[AtomicClaim]:
        cleaned = " ".join(text.strip().split())
        if not cleaned:
            return []

        raw_sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(cleaned) if s.strip()]
        claims: list[AtomicClaim] = []

        for sent_idx, sentence in enumerate(raw_sentences):
            # Split compound sentences ONLY when each resulting clause is substantial
            # and does NOT detach a leading conditional ("unless ...", "except ...")
            parts = _split_preserving_conditionals(sentence)
            for part in parts:
                part_clean = part.strip(" ;,")
                if len(part_clean) < 8:
                    continue
                if part_clean[-1] not in ".!?":
                    part_clean = f"{part_clean}."
                claims.append(
                    AtomicClaim(
                        original_sentence_idx=sent_idx,
                        text=part_clean,
                        qualifiers=extract_qualifiers(part_clean),
                        claim_type=classify_claim_type(part_clean),
                    )
                )
                if len(claims) >= max_claims:
                    return claims

        return claims


def _split_preserving_conditionals(sentence: str) -> list[str]:
    """Split independent compound clauses without severing conditional qualifiers."""
    candidates = _COMPOUND_SPLIT_RE.split(sentence)
    if len(candidates) <= 1:
        return [sentence]

    merged: list[str] = []
    for piece in candidates:
        stripped = piece.strip()
        if not stripped:
            continue
        # If this fragment starts with a qualifier or is too short to stand alone,
        # re-attach it to the previous clause so qualifiers are NEVER stripped.
        starts_with_qualifier = bool(
            re.match(r"^(?:unless|except|if|when|only|during|for\s+annual|for\s+enterprise|without)\b", stripped, re.IGNORECASE)
        )
        if merged and (starts_with_qualifier or len(stripped.split()) < 4):
            merged[-1] = f"{merged[-1]}, {stripped}"
        else:
            merged.append(stripped)

    return merged if merged else [sentence]


_DECOMPOSER_SYSTEM_PROMPT = """You are VERITY's Atomic Claim Decomposer.
Break the input text into self-contained, verifiable atomic claims.

CRITICAL RULES (NEVER VIOLATE):
1. PRESERVE ALL QUALIFIERS: Never detach conditionals, exceptions, timeframes, regions, cohorts, or severity levels from their claim.
   - BAD: "Throughput degrades under heavy load." (stripped "unless caching is enabled")
   - GOOD: "Throughput degrades under heavy load unless caching is enabled." with qualifiers=["unless caching is enabled"]
2. RESOLVE PRONOUNS: Replace ambiguous pronouns ("it", "they", "this policy") with the concrete entity from the surrounding text so each claim can be verified independently.
3. ONE FACT PER CLAIM: Split multi-fact sentences into separate atomic claims ONLY when doing so does not distort meaning or drop qualifiers.
4. PRESERVE NUMBERS & UNITS EXACTLY: Never round, generalize, or paraphrase numbers, percentages, durations, or thresholds.
5. MAP SENTENCE INDEX: Set `original_sentence_idx` (0-based) to the sentence the claim came from.
6. IGNORE PURE FILLER: Skip empty conversational filler ("Here is a summary:", "In conclusion,").
"""


class LLMClaimDecomposer:
    """Structured LLM atomic claim decomposer with strict qualifier preservation."""

    def __init__(self, llm: StructuredLLMClient, model: str | None = None) -> None:
        self.llm = llm
        self.model = model

    def decompose(self, text: str, *, max_claims: int = 25) -> list[AtomicClaim]:
        cleaned = text.strip()
        if not cleaned:
            return []

        user_prompt = (
            f"Decompose the following text into at most {max_claims} atomic verifiable claims.\n\n"
            f"INPUT TEXT:\n{cleaned}"
        )
        payload = self.llm.complete_json(
            system_prompt=_DECOMPOSER_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_DecomposedClaimsPayload,
            model=self.model,
            temperature=0.0,
        )

        claims: list[AtomicClaim] = []
        for item in payload.claims[:max_claims]:
            # Merge LLM-extracted qualifiers with deterministic regex qualifiers
            combined_qualifiers = list(dict.fromkeys([*item.qualifiers, *extract_qualifiers(item.text)]))
            claims.append(
                AtomicClaim(
                    original_sentence_idx=item.original_sentence_idx,
                    text=item.text.strip(),
                    qualifiers=combined_qualifiers,
                    claim_type=item.claim_type,
                )
            )
        return claims
