"""Deterministic document extraction and canonical text normalization."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from app.models import SourceType


class IngestionError(ValueError):
    """Base error for document ingestion failures."""


class UnsupportedFileTypeError(IngestionError):
    """Raised when a file extension is not supported in VERITY v1."""


class ScannedPDFError(IngestionError):
    """Raised when a PDF contains no extractable text layer (image/scanned PDF)."""


@dataclass(frozen=True)
class PageSpan:
    """Exact character range of a PDF page inside canonical_text."""

    page_num: int
    start_char: int
    end_char: int


@dataclass(frozen=True)
class ExtractedDocument:
    """Canonical immutable text plus optional PDF page boundary spans."""

    source_type: SourceType
    canonical_text: str
    sha256: str
    page_spans: tuple[PageSpan, ...] = ()


_MULTI_BLANK_LINES_RE = re.compile(r"\n{3,}")
_TRAILING_SPACE_RE = re.compile(r"[ \t]+$", re.MULTILINE)


def normalize_canonical_text(raw: str) -> str:
    """Normalize text deterministically into immutable canonical UTF-8 form.

    Once stored, every character offset (start_char, end_char) in VERITY
    references this exact string.
    """
    text = unicodedata.normalize("NFC", raw)
    text = text.replace("\x00", "")
    text = text.replace("\u00a0", " ")  # Non-breaking space -> ASCII space
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _TRAILING_SPACE_RE.sub("", text)
    text = _MULTI_BLANK_LINES_RE.sub("\n\n", text)
    return text.strip()


def compute_sha256(canonical_text: str) -> str:
    return hashlib.sha256(canonical_text.encode("utf-8")).hexdigest()


def detect_source_type(filename: str) -> SourceType:
    suffix = Path(filename).suffix.lower()
    if suffix in {".md", ".markdown"}:
        return SourceType.MD
    if suffix == ".txt":
        return SourceType.TXT
    if suffix == ".pdf":
        return SourceType.PDF
    raise UnsupportedFileTypeError(
        f"Unsupported file type '{suffix or 'unknown'}'. VERITY v1 accepts .md, .txt, and text-extractable .pdf files."
    )


def extract_pdf_text(content_bytes: bytes) -> ExtractedDocument:
    """Extract clean canonical text from a text-extractable PDF with page spans."""
    try:
        pdf = pymupdf.open(stream=content_bytes, filetype="pdf")
    except Exception as exc:
        raise IngestionError(f"Failed to parse PDF: {exc}") from exc

    try:
        if pdf.page_count == 0:
            raise IngestionError("PDF contains zero pages.")

        page_parts: list[str] = []
        page_spans: list[PageSpan] = []
        cursor = 0
        non_empty_pages = 0

        for idx in range(pdf.page_count):
            page = pdf.load_page(idx)
            raw_page_text = page.get_text("text") or ""
            normalized_page = normalize_canonical_text(raw_page_text)
            if not normalized_page:
                continue

            non_empty_pages += 1
            if page_parts:
                # Separator between pages in the joined canonical text
                cursor += 2  # "\n\n"
            start_char = cursor
            end_char = start_char + len(normalized_page)
            page_parts.append(normalized_page)
            page_spans.append(
                PageSpan(page_num=idx + 1, start_char=start_char, end_char=end_char)
            )
            cursor = end_char

        if non_empty_pages == 0:
            raise ScannedPDFError(
                "No extractable text layer found in PDF. VERITY v1 does not run OCR on scanned/image-only PDFs "
                "because OCR noise corrupts exact character-offset provenance."
            )

        canonical_text = "\n\n".join(page_parts)
        return ExtractedDocument(
            source_type=SourceType.PDF,
            canonical_text=canonical_text,
            sha256=compute_sha256(canonical_text),
            page_spans=tuple(page_spans),
        )
    finally:
        pdf.close()


def extract_document(filename: str, content_bytes: bytes) -> ExtractedDocument:
    """Extract and normalize a TXT, MD, or clean PDF file."""
    source_type = detect_source_type(filename)
    if source_type == SourceType.PDF:
        return extract_pdf_text(content_bytes)

    try:
        raw_text = content_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raw_text = content_bytes.decode("utf-8", errors="replace")

    canonical_text = normalize_canonical_text(raw_text)
    if not canonical_text:
        raise IngestionError(f"Document '{filename}' is empty after normalization.")

    return ExtractedDocument(
        source_type=source_type,
        canonical_text=canonical_text,
        sha256=compute_sha256(canonical_text),
        page_spans=(),
    )
