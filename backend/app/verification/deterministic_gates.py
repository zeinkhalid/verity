"""Hard deterministic verification gates (Non-Overridable Invariants #1 and #2).

These gates catch exact failure modes where NLI cross-encoders and LLMs are
notoriously weak:
1. Fabricated or paraphrased quotes (exact character-offset mismatch).
2. Swapped numbers, percentages, and incompatible units (e.g., 15m vs 60m, 24h vs 24d).
3. Direct negation / polarity inversions (e.g., refundable vs non-refundable).
4. Dropped restricting qualifiers / scope broadening (e.g., EMEA Q1 -> Global 2025).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Optional

from app.models import AtomicClaim, DeterministicFlags, DocumentRecord, RetrievedSpan

# === Exact Offset Verification (Invariant #1) ===


def verify_exact_quote_offset(
    canonical_text: str,
    start_char: int,
    end_char: int,
    verbatim_quote: str,
) -> bool:
    """Return True iff verbatim_quote matches canonical_text[start_char:end_char] identically."""
    if start_char < 0 or end_char <= start_char or end_char > len(canonical_text):
        return False
    return canonical_text[start_char:end_char] == verbatim_quote


def locate_verbatim_quote(
    canonical_text: str,
    verbatim_quote: str,
) -> Optional[tuple[int, int]]:
    """Locate an exact verbatim substring inside canonical_text, or return None."""
    if not verbatim_quote:
        return None
    idx = canonical_text.find(verbatim_quote)
    if idx == -1:
        return None
    return (idx, idx + len(verbatim_quote))


# === Numeric & Unit Normalization ===

@dataclass(frozen=True)
class Quantity:
    raw_value: float
    normalized_value: float
    dimension: str  # "percent" | "duration" | "currency" | "bytes"
    unit_raw: str
    raw_text: str


_PERCENT_RE = re.compile(r"(?P<val>[+-]?\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:%|percent\b)", re.IGNORECASE)
_CURRENCY_RE = re.compile(r"\$\s*(?P<val>\d+(?:,\d{3})*(?:\.\d+)?)")
_DURATION_RE = re.compile(
    r"(?P<val>\d+(?:\.\d+)?)\s*[-\s]?\s*"
    r"(?P<unit>milliseconds?|msecs?|ms|seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|months?|years?)\b",
    re.IGNORECASE,
)
_SHORT_DURATION_RE = re.compile(r"\b(?P<val>\d+(?:\.\d+)?)(?P<unit>ms|s|m|h|d)\b")
_BYTES_RE = re.compile(
    r"(?P<val>\d+(?:\.\d+)?)\s*(?P<unit>KB|MB|GB|TB|bytes?)\b",
    re.IGNORECASE,
)

_DURATION_TO_SECONDS: dict[str, float] = {
    "ms": 0.001,
    "msec": 0.001,
    "msecs": 0.001,
    "millisecond": 0.001,
    "milliseconds": 0.001,
    "s": 1.0,
    "sec": 1.0,
    "secs": 1.0,
    "second": 1.0,
    "seconds": 1.0,
    "m": 60.0,
    "min": 60.0,
    "mins": 60.0,
    "minute": 60.0,
    "minutes": 60.0,
    "h": 3600.0,
    "hr": 3600.0,
    "hrs": 3600.0,
    "hour": 3600.0,
    "hours": 3600.0,
    "d": 86400.0,
    "day": 86400.0,
    "days": 86400.0,
    "week": 604800.0,
    "weeks": 604800.0,
    "month": 2592000.0,
    "months": 2592000.0,
    "year": 31536000.0,
    "years": 31536000.0,
}

_BYTES_MULTIPLIER: dict[str, float] = {
    "byte": 1.0,
    "bytes": 1.0,
    "kb": 1024.0,
    "mb": 1024.0**2,
    "gb": 1024.0**3,
    "tb": 1024.0**4,
}


def extract_quantities(text: str) -> list[Quantity]:
    """Extract normalized dimensional quantities (percentages, durations, currency, bytes)."""
    quantities: list[Quantity] = []
    used_spans: list[tuple[int, int]] = []

    def _overlaps(start: int, end: int) -> bool:
        return any(not (end <= s or start >= e) for s, e in used_spans)

    for match in _PERCENT_RE.finditer(text):
        val = float(match.group("val").replace(",", ""))
        used_spans.append((match.start(), match.end()))
        quantities.append(
            Quantity(
                raw_value=val,
                normalized_value=val,
                dimension="percent",
                unit_raw="%",
                raw_text=match.group(0),
            )
        )

    for match in _CURRENCY_RE.finditer(text):
        if _overlaps(match.start(), match.end()):
            continue
        val = float(match.group("val").replace(",", ""))
        used_spans.append((match.start(), match.end()))
        quantities.append(
            Quantity(
                raw_value=val,
                normalized_value=val,
                dimension="currency",
                unit_raw="$",
                raw_text=match.group(0),
            )
        )

    for pattern in (_DURATION_RE, _SHORT_DURATION_RE):
        for match in pattern.finditer(text):
            if _overlaps(match.start(), match.end()):
                continue
            val = float(match.group("val"))
            unit_key = match.group("unit").lower()
            mult = _DURATION_TO_SECONDS.get(unit_key)
            if mult is None:
                continue
            used_spans.append((match.start(), match.end()))
            quantities.append(
                Quantity(
                    raw_value=val,
                    normalized_value=val * mult,
                    dimension="duration",
                    unit_raw=unit_key,
                    raw_text=match.group(0),
                )
            )

    for match in _BYTES_RE.finditer(text):
        if _overlaps(match.start(), match.end()):
            continue
        val = float(match.group("val"))
        unit_key = match.group("unit").lower()
        mult = _BYTES_MULTIPLIER.get(unit_key)
        if mult is None:
            continue
        used_spans.append((match.start(), match.end()))
        quantities.append(
            Quantity(
                raw_value=val,
                normalized_value=val * mult,
                dimension="bytes",
                unit_raw=unit_key,
                raw_text=match.group(0),
            )
        )

    return quantities


def check_numeric_and_unit_consistency(
    claim_text: str,
    span_text: str,
    rel_tol: float = 1e-3,
) -> tuple[bool, bool, list[str]]:
    """Compare normalized dimensional quantities between claim and source span.

    Returns:
        (numeric_mismatch, unit_mismatch, notes)
    """
    claim_qs = extract_quantities(claim_text)
    span_qs = extract_quantities(span_text)
    if not claim_qs or not span_qs:
        return (False, False, [])

    numeric_mismatch = False
    unit_mismatch = False
    notes: list[str] = []

    for cq in claim_qs:
        same_dim = [sq for sq in span_qs if sq.dimension == cq.dimension]
        if not same_dim:
            continue

        # Exact or equivalent normalized match (e.g., 15 minutes == 900 seconds)
        if any(math.isclose(cq.normalized_value, sq.normalized_value, rel_tol=rel_tol) for sq in same_dim):
            continue

        # Same raw number but different unit scaling (e.g., "24 days" vs "24 hours")
        same_raw_diff_unit = [
            sq for sq in same_dim if math.isclose(cq.raw_value, sq.raw_value, rel_tol=rel_tol)
        ]
        if same_raw_diff_unit:
            unit_mismatch = True
            numeric_mismatch = True
            notes.append(
                f"Unit mismatch: claim states '{cq.raw_text}' while source states '{same_raw_diff_unit[0].raw_text}'."
            )
        else:
            numeric_mismatch = True
            source_vals = ", ".join(f"'{sq.raw_text}'" for sq in same_dim)
            notes.append(
                f"Numeric mismatch ({cq.dimension}): claim states '{cq.raw_text}' while source states {source_vals}."
            )

    return (numeric_mismatch, unit_mismatch, notes)


# === Negation & Polarity Clash Detection ===

_CONTENT_WORD_RE = re.compile(r"[a-z]{3,}")
_STOP_WORDS = frozenset(
    {
        "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
        "have", "has", "had", "not", "but", "all", "any", "can", "may", "will",
        "must", "shall", "into", "over", "under", "within", "after", "before",
        "during", "only", "more", "less", "than", "their", "they", "them",
    }
)

_NEGATION_RE = re.compile(
    r"\b(?:not|never|no|none|cannot|can't|won't|don't|doesn't|didn't|"
    r"non-refundable|nonrefundable|prohibited|forbidden|unable\s+to|fails?\s+to|failed\s+to|without)\b",
    re.IGNORECASE,
)

_POLARITY_PAIRS: tuple[tuple[re.Pattern[str], re.Pattern[str], str], ...] = (
    (
        re.compile(r"\brefundable\b", re.IGNORECASE),
        re.compile(r"\bnon-?refundable\b", re.IGNORECASE),
        "refundable vs non-refundable",
    ),
    (
        re.compile(r"\b(?:improves?|increases?|grew|growth|gains?|higher|outperforms?)\b", re.IGNORECASE),
        re.compile(r"\b(?:degrades?|decreases?|dropped|drops?|declined?|lower|worse|underperforms?|fails?)\b", re.IGNORECASE),
        "positive vs negative trend",
    ),
    (
        re.compile(r"\b(?:allowed|permitted|enabled|supported|approved)\b", re.IGNORECASE),
        re.compile(r"\b(?:prohibited|forbidden|disabled|unsupported|denied|deprecated)\b", re.IGNORECASE),
        "allowed vs prohibited",
    ),
)


def _content_tokens(text: str) -> set[str]:
    return {w for w in _CONTENT_WORD_RE.findall(text.lower()) if w not in _STOP_WORDS}


def compute_topic_overlap(claim_text: str, span_text: str) -> tuple[int, float]:
    """Return (shared_content_token_count, claim_coverage_ratio) for topic relevance gating."""
    c_tokens = _content_tokens(claim_text)
    s_tokens = _content_tokens(span_text)
    if not c_tokens or not s_tokens:
        return (0, 0.0)
    shared = len(c_tokens & s_tokens)
    return (shared, shared / len(c_tokens))


def check_negation_clash(claim_text: str, span_text: str) -> tuple[bool, list[str]]:
    """Detect direct polarity inversions on overlapping domain content."""
    overlap = _content_tokens(claim_text) & _content_tokens(span_text)
    if len(overlap) < 2:
        return (False, [])

    notes: list[str] = []

    # Check explicit antonym polarity pairs first (works even for 'refundable' vs 'non-refundable')
    for pos_re, neg_re, label in _POLARITY_PAIRS:
        c_pos = bool(pos_re.search(claim_text)) and not bool(neg_re.search(claim_text))
        c_neg = bool(neg_re.search(claim_text))
        s_pos = bool(pos_re.search(span_text)) and not bool(neg_re.search(span_text))
        s_neg = bool(neg_re.search(span_text))
        if (c_pos and s_neg) or (c_neg and s_pos):
            notes.append(f"Polarity clash detected ({label}).")
            return (True, notes)

    # Check asymmetric explicit negation marker
    c_has_neg = bool(_NEGATION_RE.search(claim_text))
    s_has_neg = bool(_NEGATION_RE.search(span_text))
    if c_has_neg != s_has_neg and len(overlap) >= 3:
        notes.append("Negation polarity asymmetry between claim and source span.")
        return (True, notes)

    return (False, [])


# === Scope & Qualifier Drop Detection ===

_QUARTER_RE = re.compile(r"\b(Q[1-4])\b", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(20\d{2})\b")

_SCOPE_MARKERS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bEMEA\b"), "EMEA"),
    (re.compile(r"\bAPAC\b"), "APAC"),
    (re.compile(r"\b(?:North America|EU|UK|US-only)\b", re.IGNORECASE), "regional scope"),
    (re.compile(r"\bP0\b"), "P0 severity"),
    (re.compile(r"\bP1\b"), "P1 severity"),
    (re.compile(r"\bannual\s+enterprise\b", re.IGNORECASE), "annual enterprise"),
    (re.compile(r"\benterprise\b", re.IGNORECASE), "enterprise"),
    (re.compile(r"\bsynthetic\b", re.IGNORECASE), "synthetic benchmark"),
    (re.compile(r"\b(?:out-of-domain|OOD)\b", re.IGNORECASE), "out-of-domain"),
    (re.compile(r"\bin\s+vitro\b", re.IGNORECASE), "in vitro"),
    (re.compile(r"\b(?:mice|murine|animal\s+models?)\b", re.IGNORECASE), "animal model"),
    (re.compile(r"\b(?:young\s+adults|older\s+adults|aged\s+\d+\s*[-–]\s*\d+)\b", re.IGNORECASE), "age cohort"),
    (re.compile(r"\b(?:unless|except(?:\s+for|\s+when)?|only\s+for|only\s+when|only\s+in)\b", re.IGNORECASE), "conditional exception"),
)

_BROADENING_RE = re.compile(
    r"\b(?:global|globally|worldwide|all\s+customers|all\s+plans|every|always|consistently|universally)\b",
    re.IGNORECASE,
)


def check_qualifier_and_scope_drift(
    claim_text: str,
    span_text: str,
) -> tuple[bool, list[str]]:
    """Detect when a claim drops restricting temporal, geographic, or cohort qualifiers from source."""
    overlap = _content_tokens(claim_text) & _content_tokens(span_text)
    if len(overlap) < 2:
        return (False, [])

    dropped: list[str] = []

    # Quarter dropped (e.g., source says "Q1 2025", claim says "2025" without "Q1")
    span_quarters = {m.group(1).upper() for m in _QUARTER_RE.finditer(span_text)}
    claim_quarters = {m.group(1).upper() for m in _QUARTER_RE.finditer(claim_text)}
    missing_quarters = span_quarters - claim_quarters
    if missing_quarters:
        dropped.append(f"timeframe {', '.join(sorted(missing_quarters))}")

    # Year mismatch or dropped year when claim mentions a year
    span_years = {m.group(1) for m in _YEAR_RE.finditer(span_text)}
    claim_years = {m.group(1) for m in _YEAR_RE.finditer(claim_text)}
    if claim_years and span_years and not (claim_years & span_years):
        dropped.append(
            f"year mismatch (claim {', '.join(sorted(claim_years))} vs source {', '.join(sorted(span_years))})"
        )

    # Explicit scope/cohort/severity/exception markers present in span but missing in claim
    for pattern, label in _SCOPE_MARKERS:
        if pattern.search(span_text) and not pattern.search(claim_text):
            dropped.append(label)

    if not dropped:
        return (False, [])

    broadened = bool(_BROADENING_RE.search(claim_text))
    prefix = "Scope broadened & qualifier dropped" if broadened else "Restricting qualifier dropped"
    return (True, [f"{prefix}: source specifies {', '.join(dropped)}."])


# === Combined Deterministic Gate Entry Point ===


def evaluate_deterministic_gates(
    claim: AtomicClaim,
    span: RetrievedSpan,
    document: DocumentRecord,
) -> DeterministicFlags:
    """Run all hard deterministic checks for a (claim, candidate_span) pair."""
    offset_ok = verify_exact_quote_offset(
        canonical_text=document.canonical_text,
        start_char=span.start_char,
        end_char=span.end_char,
        verbatim_quote=span.text,
    )

    notes: list[str] = []
    if not offset_ok:
        notes.append("Exact character-offset verification failed for candidate span.")

    num_mismatch, unit_mismatch, num_notes = check_numeric_and_unit_consistency(
        claim.text, span.text
    )
    neg_clash, neg_notes = check_negation_clash(claim.text, span.text)
    qual_dropped, qual_notes = check_qualifier_and_scope_drift(claim.text, span.text)

    notes.extend(num_notes)
    notes.extend(neg_notes)
    notes.extend(qual_notes)

    return DeterministicFlags(
        offset_verified=offset_ok,
        numeric_mismatch=num_mismatch,
        unit_mismatch=unit_mismatch,
        negation_clash=neg_clash,
        qualifier_dropped=qual_dropped,
        notes=notes,
    )
