"""Tests for Invariant #1: Exact character-offset provenance across MD, TXT, and clean PDFs."""

from __future__ import annotations

import pymupdf
import pytest

from app.ingestion.chunker import chunk_canonical_text
from app.ingestion.normalizer import (
    ScannedPDFError,
    UnsupportedFileTypeError,
    extract_document,
    normalize_canonical_text,
)
from app.models import SourceType


def _make_pdf_bytes(pages: list[str]) -> bytes:
    pdf = pymupdf.open()
    for page_text in pages:
        page = pdf.new_page()
        if page_text:
            page.insert_text((72, 72), page_text)
    data = pdf.tobytes()
    pdf.close()
    return data


def test_markdown_exact_offset_invariant_with_overlap_and_headings() -> None:
    raw_md = (
        "# Refund Policy v2.1\r\n\r\n"
        "Standard customers may request a full refund within 30 calendar days of purchase. "
        "Requests must include the original invoice number and account email. "
        "Refunds are issued back to the original payment method within 7 business days.\r\n\r\n\r\n"
        "## Enterprise Exceptions\r\n\r\n"
        "Annual enterprise contracts are subject to a 14-day refund window instead of 30 days. "
        "Custom onboarding fees are non-refundable once kickoff begins.   \r\n"
    )
    extracted = extract_document("refund_policy.md", raw_md.encode("utf-8"))
    assert extracted.source_type == SourceType.MD

    chunks = chunk_canonical_text(
        doc_id="doc_test_md",
        workspace_id="ws_test",
        canonical_text=extracted.canonical_text,
        target_chars=160,
        max_chars=260,
        overlap_sentences=1,
    )

    assert len(chunks) >= 2
    for chunk in chunks:
        # Hard Provenance Invariant: exact character slice matches chunk.text
        assert extracted.canonical_text[chunk.start_char : chunk.end_char] == chunk.text

    # Verify section heading tracking picks up the second heading
    headings = {c.section_heading for c in chunks}
    assert "Refund Policy v2.1" in headings
    assert "Enterprise Exceptions" in headings


def test_txt_oversized_single_sentence_preserves_offsets() -> None:
    long_sentence = " ".join(f"token{i}" for i in range(250)) + "."
    canonical = normalize_canonical_text(long_sentence)

    chunks = chunk_canonical_text(
        doc_id="doc_long",
        workspace_id="ws_test",
        canonical_text=canonical,
        target_chars=200,
        max_chars=300,
        overlap_sentences=1,
    )

    assert len(chunks) >= 5
    for chunk in chunks:
        assert len(chunk.text) <= 300
        assert canonical[chunk.start_char : chunk.end_char] == chunk.text


def test_clean_pdf_extracts_page_numbers_and_exact_offsets() -> None:
    pdf_bytes = _make_pdf_bytes(
        [
            "RFC-012 Authentication Specification. JWT access tokens expire after 60 minutes.",
            "RFC-019 Security Hardening. All JWT access tokens must expire after 15 minutes.",
        ]
    )
    extracted = extract_document("rfcs.pdf", pdf_bytes)
    assert extracted.source_type == SourceType.PDF
    assert len(extracted.page_spans) == 2

    chunks = chunk_canonical_text(
        doc_id="doc_pdf",
        workspace_id="ws_test",
        canonical_text=extracted.canonical_text,
        target_chars=70,
        max_chars=120,
        overlap_sentences=0,
        page_spans=extracted.page_spans,
    )

    assert len(chunks) >= 2
    for chunk in chunks:
        assert extracted.canonical_text[chunk.start_char : chunk.end_char] == chunk.text

    pages_seen = {c.page_num for c in chunks}
    assert 1 in pages_seen
    assert 2 in pages_seen


def test_scanned_empty_pdf_rejected_explicitly() -> None:
    # A PDF with two blank/image-only pages (no text layer)
    blank_pdf = _make_pdf_bytes(["", ""])
    with pytest.raises(ScannedPDFError, match="No extractable text layer"):
        extract_document("scanned_contract.pdf", blank_pdf)


def test_unsupported_extension_rejected() -> None:
    with pytest.raises(UnsupportedFileTypeError):
        extract_document("spreadsheet.xlsx", b"fake-bytes")
