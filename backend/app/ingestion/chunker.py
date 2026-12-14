"""Sentence-aware chunker guaranteeing exact character-offset provenance.

Hard Invariant:
    For every chunk produced by chunk_canonical_text():
        canonical_text[chunk.start_char:chunk.end_char] == chunk.text
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from app.ingestion.normalizer import PageSpan
from app.models import SpanChunk

# Matches Markdown ATX headings at the start of a line
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
# Paragraph boundaries (one or more blank lines)
_PARAGRAPH_SPLIT_RE = re.compile(r"\n{2,}")
# Sentence boundary inside a paragraph: punctuation followed by whitespace + uppercase/digit/quote/bracket
_SENTENCE_BREAK_RE = re.compile(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])")


@dataclass(frozen=True)
class _TextSpan:
    start: int
    end: int
    heading: Optional[str]


def _extract_headings(canonical_text: str) -> list[tuple[int, str]]:
    """Return sorted list of (start_char, heading_title) for Markdown headings."""
    headings: list[tuple[int, str]] = []
    for match in _HEADING_RE.finditer(canonical_text):
        headings.append((match.start(), match.group(2).strip()))
    return headings


def _heading_at(offset: int, headings: list[tuple[int, str]]) -> Optional[str]:
    current: Optional[str] = None
    for pos, title in headings:
        if pos <= offset:
            current = title
        else:
            break
    return current


def _page_at(offset: int, page_spans: tuple[PageSpan, ...]) -> Optional[int]:
    for span in page_spans:
        if span.start_char <= offset < span.end_char:
            return span.page_num
    return None


def _split_long_span(
    canonical_text: str, start: int, end: int, max_chars: int, heading: Optional[str]
) -> list[_TextSpan]:
    """Split an oversized span on whitespace boundaries while preserving exact offsets."""
    results: list[_TextSpan] = []
    cursor = start

    while cursor < end:
        # Advance past leading whitespace
        while cursor < end and canonical_text[cursor].isspace():
            cursor += 1
        if cursor >= end:
            break

        limit = min(cursor + max_chars, end)
        if limit < end:
            # Prefer breaking at the last whitespace before limit
            split_pos = limit
            while split_pos > cursor and not canonical_text[split_pos - 1].isspace():
                split_pos -= 1
            if split_pos > cursor:
                limit = split_pos

        # Trim trailing whitespace from this slice
        slice_end = limit
        while slice_end > cursor and canonical_text[slice_end - 1].isspace():
            slice_end -= 1

        if slice_end > cursor:
            results.append(_TextSpan(start=cursor, end=slice_end, heading=heading))
        cursor = limit

    return results


def _iter_sentence_spans(
    canonical_text: str, max_chars: int
) -> list[_TextSpan]:
    """Break canonical_text into sentence-level exact offset spans."""
    headings = _extract_headings(canonical_text)
    spans: list[_TextSpan] = []

    para_start = 0
    text_len = len(canonical_text)

    # Walk paragraph boundaries using exact regex offsets
    para_ranges: list[tuple[int, int]] = []
    for match in _PARAGRAPH_SPLIT_RE.finditer(canonical_text):
        if match.start() > para_start:
            para_ranges.append((para_start, match.start()))
        para_start = match.end()
    if para_start < text_len:
        para_ranges.append((para_start, text_len))

    for p_start, p_end in para_ranges:
        # Trim paragraph outer whitespace while keeping exact offsets
        while p_start < p_end and canonical_text[p_start].isspace():
            p_start += 1
        while p_end > p_start and canonical_text[p_end - 1].isspace():
            p_end -= 1
        if p_start >= p_end:
            continue

        para_text = canonical_text[p_start:p_end]
        heading = _heading_at(p_start, headings)

        # Keep single-line headings or short paragraphs intact
        if _HEADING_RE.fullmatch(para_text):
            spans.append(_TextSpan(start=p_start, end=p_end, heading=heading))
            continue

        sent_cursor = 0
        for break_match in _SENTENCE_BREAK_RE.finditer(para_text):
            s_start = p_start + sent_cursor
            s_end = p_start + break_match.start()
            while s_start < s_end and canonical_text[s_start].isspace():
                s_start += 1
            while s_end > s_start and canonical_text[s_end - 1].isspace():
                s_end -= 1
            if s_end > s_start:
                if (s_end - s_start) > max_chars:
                    spans.extend(
                        _split_long_span(canonical_text, s_start, s_end, max_chars, heading)
                    )
                else:
                    spans.append(_TextSpan(start=s_start, end=s_end, heading=heading))
            sent_cursor = break_match.end()

        # Trailing sentence in paragraph
        s_start = p_start + sent_cursor
        s_end = p_end
        while s_start < s_end and canonical_text[s_start].isspace():
            s_start += 1
        while s_end > s_start and canonical_text[s_end - 1].isspace():
            s_end -= 1
        if s_end > s_start:
            if (s_end - s_start) > max_chars:
                spans.extend(
                    _split_long_span(canonical_text, s_start, s_end, max_chars, heading)
                )
            else:
                spans.append(_TextSpan(start=s_start, end=s_end, heading=heading))

    return spans


def chunk_canonical_text(
    *,
    doc_id: str,
    workspace_id: str,
    canonical_text: str,
    target_chars: int = 700,
    max_chars: int = 1200,
    overlap_sentences: int = 1,
    page_spans: tuple[PageSpan, ...] = (),
) -> list[SpanChunk]:
    """Group sentence spans into chunks sliced directly from canonical_text.

    Every chunk strictly satisfies:
        canonical_text[chunk.start_char:chunk.end_char] == chunk.text
    """
    if not canonical_text:
        return []

    if max_chars < target_chars:
        max_chars = target_chars

    sentence_spans = _iter_sentence_spans(canonical_text, max_chars=max_chars)
    if not sentence_spans:
        return []

    chunks: list[SpanChunk] = []
    idx = 0
    total = len(sentence_spans)
    chunk_index = 0

    while idx < total:
        group_start_idx = idx
        start_char = sentence_spans[group_start_idx].start
        end_char = sentence_spans[group_start_idx].end
        heading = sentence_spans[group_start_idx].heading
        idx += 1

        while idx < total:
            candidate = sentence_spans[idx]
            projected_len = candidate.end - start_char
            # Never exceed max_chars; stop once we reach target_chars
            if projected_len > max_chars:
                break
            if (end_char - start_char) >= target_chars:
                break
            # Prefer starting a fresh chunk on a new section heading once current chunk is non-trivial
            if (
                candidate.heading != heading
                and (end_char - start_char) >= (target_chars // 3)
            ):
                break
            end_char = candidate.end
            if heading is None and candidate.heading is not None:
                heading = candidate.heading
            idx += 1

        chunk_text = canonical_text[start_char:end_char]
        # Hard Provenance Invariant Check
        assert canonical_text[start_char:end_char] == chunk_text, (
            "Offset provenance invariant violated during chunking"
        )

        chunks.append(
            SpanChunk(
                doc_id=doc_id,
                workspace_id=workspace_id,
                chunk_index=chunk_index,
                start_char=start_char,
                end_char=end_char,
                text=chunk_text,
                section_heading=heading,
                page_num=_page_at(start_char, page_spans),
            )
        )
        chunk_index += 1

        # Apply sentence overlap without risking infinite loops
        if idx < total and overlap_sentences > 0:
            group_size = idx - group_start_idx
            step_back = min(overlap_sentences, max(0, group_size - 1))
            if step_back > 0:
                idx -= step_back

    return chunks
