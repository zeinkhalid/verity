"""Transparent stylometric AI-style analyzer and natural voice polisher.

Instead of opaque black-box "AI detector %" claims, every score is derived
from measurable, inspectable writing signals:
- Sentence-length burstiness (coefficient of variation across sentence lengths)
- Length-normalized lexical diversity (root type-token ratio)
- Exact-offset detection of overused AI-slop / stiff filler phrases
- Repetitive sentence opener detection
"""

from __future__ import annotations

import logging
import math
import re
import statistics
from typing import Optional

logger = logging.getLogger(__name__)

from app.llm.adapter import LLMError, StructuredLLMClient
from app.models import (
    WritingAnalysisResponse,
    WritingMetrics,
    WritingPolishResponse,
    WritingStyleFlag,
)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])")
_WORD_RE = re.compile(r"[A-Za-z']+")
_PASSIVE_RE = re.compile(
    r"\b(?:is|are|was|were|be|been|being)\s+[a-z]{3,}(?:ed|en)\b", re.IGNORECASE
)

# Exact overused AI-slop / stiff filler patterns with concrete plain-English replacements
_CLICHE_PATTERNS: tuple[tuple[re.Pattern[str], str, str, Optional[str]], ...] = (
    (
        re.compile(r"\bin today'?s fast-paced world\b,?\s*", re.IGNORECASE),
        "ai_cliche",
        "Cut generic filler opener and start directly with your point.",
        "",
    ),
    (
        re.compile(r"\bit is (?:important|worth|crucial|essential) to note that\s+", re.IGNORECASE),
        "wordy_filler",
        "Delete throat-clearing phrase; state the fact directly.",
        "",
    ),
    (
        re.compile(r"\bdelve(?:s|d)?\s+into\b", re.IGNORECASE),
        "ai_cliche",
        "Replace 'delve into' with 'examine', 'look at', or 'explore'.",
        "examine",
    ),
    (
        re.compile(r"\bplays?\s+a\s+(?:crucial|pivotal|vital|key)\s+role\s+in\b", re.IGNORECASE),
        "ai_cliche",
        "Use a stronger verb like 'drives', 'shapes', or 'matters for'.",
        "drives",
    ),
    (
        re.compile(r"\b(?:a\s+)?testament\s+to\b", re.IGNORECASE),
        "ai_cliche",
        "Replace with 'shows' or 'reflects'.",
        "proof of",
    ),
    (
        re.compile(r"\btapestry\s+of\b", re.IGNORECASE),
        "ai_cliche",
        "Replace cliché metaphor with 'mix of' or 'range of'.",
        "mix of",
    ),
    (
        re.compile(r"\bmultifaceted\b", re.IGNORECASE),
        "ai_cliche",
        "Use a concrete word like 'complex' or 'varied'.",
        "complex",
    ),
    (
        re.compile(r"\bever-evolving\b", re.IGNORECASE),
        "ai_cliche",
        "Replace with 'changing' or 'growing'.",
        "changing",
    ),
    (
        re.compile(r"\bgame-changer\b", re.IGNORECASE),
        "ai_cliche",
        "Be specific about what actually improved.",
        "major shift",
    ),
    (
        re.compile(r"\bunderscores?\s+the\s+importance\s+of\b", re.IGNORECASE),
        "ai_cliche",
        "Replace with 'shows why ... matters'.",
        "highlights",
    ),
    (
        re.compile(r"\bnavigate\s+the\s+complexities\s+of\b", re.IGNORECASE),
        "ai_cliche",
        "Replace with 'handle' or 'work through'.",
        "handle",
    ),
    (
        re.compile(r"\bfoster\s+a\s+sense\s+of\b", re.IGNORECASE),
        "ai_cliche",
        "Replace with 'build' or 'encourage'.",
        "build",
    ),
    (
        re.compile(r"\bin\s+order\s+to\b", re.IGNORECASE),
        "wordy_filler",
        "Tighten 'in order to' to simply 'to'.",
        "to",
    ),
    (
        re.compile(r"\butilize(?:s|d)?\b", re.IGNORECASE),
        "wordy_filler",
        "Prefer plain 'use' over inflated 'utilize'.",
        "use",
    ),
    (
        re.compile(r"\ba\s+multitude\s+of\b", re.IGNORECASE),
        "wordy_filler",
        "Tighten to 'many' or an exact number.",
        "many",
    ),
    (
        re.compile(r"\b(?:moreover|furthermore|additionally),\s*", re.IGNORECASE),
        "ai_cliche",
        "Avoid stacking formal transition adverbs; connect ideas naturally.",
        "",
    ),
    (
        re.compile(r"\bin\s+conclusion,\s*", re.IGNORECASE),
        "wordy_filler",
        "End cleanly on your takeaway without announcing 'In conclusion,'.",
        "",
    ),
    (
        re.compile(r"\bnot\s+only\s+[^.,;]{3,60},?\s+but\s+also\b", re.IGNORECASE),
        "ai_cliche",
        "Avoid overused 'not only ..., but also' phrasing; state both points directly.",
        None,
    ),
    (
        re.compile(r"\bshed(?:s|ding)?\s+light\s+on\b", re.IGNORECASE),
        "ai_cliche",
        "Replace 'shed light on' with 'clarifies', 'explains', or 'shows'.",
        "clarifies",
    ),
    (
        re.compile(r"\bpave(?:s|d|ing)?\s+the\s+way\s+for\b", re.IGNORECASE),
        "ai_cliche",
        "Replace with 'enables', 'allows', or 'leads to'.",
        "enables",
    ),
    (
        re.compile(r"\bin\s+the\s+(?:ever-changing|rapidly\s+evolving|modern)\s+landscape\s+of\b", re.IGNORECASE),
        "ai_cliche",
        "Cut vague 'landscape of' throat-clearing and name the actual topic.",
        "in",
    ),
)

_TONE_PROMPTS: dict[str, str] = {
    "natural": (
        "You are an expert human writing editor helping a university student sound clear, genuine, and sharp.\n"
        "Rewrite the text so it reads like thoughtful human prose:\n"
        "- Vary sentence cadence deliberately: pair crisp 6-11 word sentences with richer 18-24 word sentences.\n"
        "- Eliminate AI tells completely: remove 'delve', 'tapestry', 'testament', 'underscores', 'multifaceted', "
        "'moreover/furthermore/additionally', 'in conclusion', 'it is important to note', 'not only ... but also', "
        "and repetitive em-dash interruptions.\n"
        "- Replace weak passive constructions and abstract nouns with concrete, active verbs.\n"
        "- Preserve EVERY fact, number, statistic, proper noun, citation, and intended meaning 100% accurately.\n"
        "- Match the language of the input naturally."
    ),
    "academic": (
        "You are an editorial copyeditor for a top university journal.\n"
        "Rewrite this draft in crisp, authoritative, natural academic prose:\n"
        "- Keep arguments precise, direct, and logically connected without stiff filler transitions ('moreover', 'furthermore') "
        "or inflated buzzwords ('delve', 'multifaceted', 'underscores the importance').\n"
        "- Vary sentence structure naturally so the prose flows smoothly when read aloud.\n"
        "- Preserve EVERY fact, statistic, technical term, citation, and nuance with strict accuracy."
    ),
    "concise": (
        "You are a ruthless editorial line editor.\n"
        "Tighten and rewrite this draft to be ~25-35% shorter, punchy, and crystal clear:\n"
        "- Cut throat-clearing openers, redundant modifiers, and passive voice.\n"
        "- Keep strong concrete verbs and natural sentence rhythm.\n"
        "- Preserve EVERY core fact, number, threshold, and qualifier accurately."
    ),
}


def analyze_writing(text: str) -> WritingAnalysisResponse:
    """Compute transparent stylometric signals and exact-offset robotic phrasing flags."""
    cleaned = text.strip()
    words = _WORD_RE.findall(cleaned)
    word_count = len(words)

    raw_sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(cleaned) if s.strip()]
    sentence_count = max(1, len(raw_sentences))
    sent_lengths = [max(1, len(_WORD_RE.findall(s))) for s in raw_sentences] or [word_count]
    avg_len = sum(sent_lengths) / len(sent_lengths)

    # 1. Burstiness (sentence-length variation — humans naturally vary rhythm)
    if len(sent_lengths) >= 3 and avg_len > 0:
        cv = statistics.pstdev(sent_lengths) / avg_len
        # Typical natural prose CV ~0.40–0.65; flat robotic prose CV ~0.08–0.22
        burstiness = int(round(min(100.0, max(10.0, (cv / 0.55) * 100.0))))
    elif len(sent_lengths) == 2:
        diff = abs(sent_lengths[0] - sent_lengths[1])
        burstiness = int(round(min(90.0, max(45.0, 45.0 + diff * 3.5))))
    else:
        burstiness = 65  # Neutral when only 1 sentence provided

    # 2. Length-normalized lexical diversity (Guiraud's root TTR: unique / sqrt(N))
    lower_words = [w.lower() for w in words]
    unique_count = len(set(lower_words))
    if word_count > 0:
        guiraud = unique_count / math.sqrt(word_count)
        # Normal prose sits around 5.0–8.5 on short/medium passages
        lexical_diversity = int(round(min(100.0, max(15.0, (guiraud / 7.5) * 100.0))))
    else:
        lexical_diversity = 0

    # 3. Exact-offset AI cliché & stiff filler spans
    flags: list[WritingStyleFlag] = []
    for pattern, category, suggestion, _ in _CLICHE_PATTERNS:
        for match in pattern.finditer(cleaned):
            flags.append(
                WritingStyleFlag(
                    start_char=match.start(),
                    end_char=match.end(),
                    flagged_text=match.group(0).strip(),
                    category=category,
                    suggestion=suggestion,
                )
            )

    # 4. Repetitive sentence openers
    opener_counts: dict[str, int] = {}
    for s in raw_sentences:
        first_words = _WORD_RE.findall(s)
        if first_words:
            opener = first_words[0].lower()
            opener_counts[opener] = opener_counts.get(opener, 0) + 1
    repeated_openers = {k for k, v in opener_counts.items() if v >= 3}

    # 5. Passive voice estimate
    passive_hits = len(_PASSIVE_RE.findall(cleaned))
    passive_pct = round(min(100.0, (passive_hits / sentence_count) * 100.0), 1)

    # Combine transparent signals into a 0–100 Naturalness Score
    cliche_density = (len(flags) / max(1, sentence_count))
    cliche_penalty = min(45.0, len(flags) * 9.0 + cliche_density * 14.0)
    opener_penalty = min(15.0, len(repeated_openers) * 8.0)
    passive_penalty = 8.0 if passive_pct > 40.0 else 0.0

    raw_score = (
        0.45 * burstiness
        + 0.35 * lexical_diversity
        + 20.0
        - cliche_penalty
        - opener_penalty
        - passive_penalty
    )
    naturalness_score = int(round(min(100.0, max(5.0, raw_score))))

    if naturalness_score >= 75:
        style_label = "Natural & Clear"
    elif naturalness_score >= 50:
        style_label = "Slightly Stiff / Mixed"
    else:
        style_label = "Formulaic / AI-Like Style"

    # Concrete, actionable editing tips
    tips: list[str] = []
    if flags:
        tips.append(
            f"Found {len(flags)} robotic or wordy filler phrase(s) — trimming them immediately makes your draft sound more natural."
        )
    if len(sent_lengths) >= 3 and burstiness < 45:
        tips.append(
            "Your sentences are very uniform in length. Try mixing a short 6–10 word punchy sentence with longer explanations."
        )
    if repeated_openers:
        tips.append(
            f"Multiple sentences start with the same word ({', '.join(sorted(repeated_openers))}). Vary how you open sentences."
        )
    if passive_pct > 40.0:
        tips.append(
            "High passive voice detected — switch a few sentences to active verbs for clearer flow."
        )
    if not tips:
        tips.append("Strong rhythm and clean wording — no major robotic patterns detected.")

    flags.sort(key=lambda f: f.start_char)

    return WritingAnalysisResponse(
        naturalness_score=naturalness_score,
        style_label=style_label,
        disclaimer=(
            "Transparent stylometric analysis (sentence rhythm, vocabulary variety, and filler phrases) "
            "— helps you improve clarity, not a claim of definitive authorship detection."
        ),
        metrics=WritingMetrics(
            word_count=word_count,
            sentence_count=len(raw_sentences),
            avg_sentence_length=round(avg_len, 1),
            burstiness_score=burstiness,
            lexical_diversity=lexical_diversity,
            cliche_count=len(flags),
            passive_voice_pct=passive_pct,
        ),
        flags=flags,
        tips=tips,
    )


def _deterministic_polish(text: str) -> str:
    """Offline fallback polisher: removes stiff clichés/fillers and fixes sentence casing."""
    result = text.strip()
    for pattern, _, _, replacement in _CLICHE_PATTERNS:
        if replacement is not None:
            result = pattern.sub(replacement, result)

    # Clean double spaces and spacing before punctuation
    result = re.sub(r"[ \t]{2,}", " ", result)
    result = re.sub(r"\s+([,.;:!?])", r"\1", result)
    result = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), result)
    return result.strip()


def polish_writing(
    *,
    text: str,
    tone: str = "natural",
    llm_client: Optional[StructuredLLMClient] = None,
    model: Optional[str] = None,
) -> WritingPolishResponse:
    """Rewrite stiff drafts into clearer, more natural prose with before/after scoring."""
    normalized_tone = tone.strip().lower()
    if normalized_tone not in _TONE_PROMPTS:
        normalized_tone = "natural"

    before = analyze_writing(text)
    polished: Optional[str] = None
    used_llm = False

    if llm_client is not None:
        system_prompt = (
            f"{_TONE_PROMPTS[normalized_tone]}\n"
            "Return ONLY the rewritten text — no preamble, no quotes, no bullet commentary."
        )
        flagged_phrases = sorted({f.flagged_text for f in before.flags if f.flagged_text})
        guidance_lines: list[str] = []
        if flagged_phrases:
            guidance_lines.append(
                "MUST REMOVE/REPLACE THESE FLAGGED PHRASES: " + ", ".join(f'"{p}"' for p in flagged_phrases)
            )
        if before.metrics.burstiness_score < 60:
            guidance_lines.append(
                "SENTENCE RHYTHM FIX: Vary sentence lengths clearly (mix short 6-9 word sentences with longer 18-24 word sentences)."
            )
        guidance_block = (
            "STYLE DIAGNOSTICS TO FIX:\n" + "\n".join(f"- {g}" for g in guidance_lines) + "\n\n"
            if guidance_lines
            else ""
        )
        user_prompt = f"{guidance_block}TEXT TO REWRITE:\n{text.strip()}"
        try:
            polished = llm_client.complete_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                model=model,
                temperature=0.45,
            )
            used_llm = True
        except LLMError as exc:
            logger.warning("LLM writing polish failed; using deterministic fallback: %s", exc)
            polished = None

    if not polished:
        polished = _deterministic_polish(text)

    after = analyze_writing(polished)
    return WritingPolishResponse(
        tone=normalized_tone,
        original_text=text.strip(),
        polished_text=polished,
        used_llm=used_llm,
        before_analysis=before,
        after_analysis=after,
    )
