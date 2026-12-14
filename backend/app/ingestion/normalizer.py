"""Deterministic document extraction, multimodal transcription, and canonical text normalization."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pymupdf

from app.ingestion.multimodal import (
    MEDIA_MIME_TYPES,
    MediaTranscriber,
    extract_csv_text,
    extract_docx_text,
    extract_pptx_slides,
    transcribe_media_with_gemini,
)
from app.models import SourceType


class IngestionError(ValueError):
    """Base error for document ingestion failures."""


class UnsupportedFileTypeError(IngestionError):
    """Raised when a file extension is not supported."""


class ScannedPDFError(IngestionError):
    """Raised when a PDF contains no extractable text layer (image/scanned PDF)."""


@dataclass(frozen=True)
class PageSpan:
    """Exact character range of a PDF page or PPTX slide inside canonical_text."""

    page_num: int
    start_char: int
    end_char: int


@dataclass(frozen=True)
class ExtractedDocument:
    """Canonical immutable text plus optional page/slide boundary spans."""

    source_type: SourceType
    canonical_text: str
    sha256: str
    page_spans: tuple[PageSpan, ...] = ()


_MULTI_BLANK_LINES_RE = re.compile(r"\n{3,}")
_TRAILING_SPACE_RE = re.compile(r"[ \t]+$", re.MULTILINE)

_AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
_VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".mpeg"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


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
    if suffix == ".pptx":
        return SourceType.PPTX
    if suffix == ".docx":
        return SourceType.DOCX
    if suffix == ".csv":
        return SourceType.CSV
    if suffix in _AUDIO_EXTS:
        return SourceType.AUDIO
    if suffix in _VIDEO_EXTS:
        return SourceType.VIDEO
    if suffix in _IMAGE_EXTS:
        return SourceType.IMAGE
    raise UnsupportedFileTypeError(
        f"Unsupported file type '{suffix or 'unknown'}'. Supported formats: "
        ".pdf, .pptx, .docx, .md, .txt, .csv, audio (.mp3, .wav, .m4a), "
        "video (.mp4, .mov, .webm), and images (.png, .jpg, .webp)."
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


def extract_pptx_document(content_bytes: bytes) -> ExtractedDocument:
    """Extract PowerPoint (.pptx) slides + speaker notes with per-slide spans."""
    try:
        slides = extract_pptx_slides(content_bytes)
    except Exception as exc:
        raise IngestionError(f"Failed to parse PowerPoint (.pptx): {exc}") from exc

    slide_parts: list[str] = []
    slide_spans: list[PageSpan] = []
    cursor = 0

    for slide_num, raw_slide in slides:
        normalized_slide = normalize_canonical_text(raw_slide)
        if not normalized_slide:
            continue
        if slide_parts:
            cursor += 2  # "\n\n"
        start_char = cursor
        end_char = start_char + len(normalized_slide)
        slide_parts.append(normalized_slide)
        slide_spans.append(
            PageSpan(page_num=slide_num, start_char=start_char, end_char=end_char)
        )
        cursor = end_char

    if not slide_parts:
        raise IngestionError("PowerPoint presentation contains no extractable text.")

    canonical_text = "\n\n".join(slide_parts)
    return ExtractedDocument(
        source_type=SourceType.PPTX,
        canonical_text=canonical_text,
        sha256=compute_sha256(canonical_text),
        page_spans=tuple(slide_spans),
    )


def extract_document(
    filename: str,
    content_bytes: bytes,
    media_transcriber: Optional[MediaTranscriber] = None,
) -> ExtractedDocument:
    """Extract and normalize documents (PDF, PPTX, DOCX, MD, TXT, CSV) or transcribe media."""
    source_type = detect_source_type(filename)

    if source_type == SourceType.PDF:
        return extract_pdf_text(content_bytes)

    if source_type == SourceType.PPTX:
        return extract_pptx_document(content_bytes)

    if source_type == SourceType.DOCX:
        try:
            raw_text = extract_docx_text(content_bytes)
        except Exception as exc:
            raise IngestionError(f"Failed to parse Word document (.docx): {exc}") from exc
    elif source_type == SourceType.CSV:
        try:
            raw_text = extract_csv_text(content_bytes)
        except Exception as exc:
            raise IngestionError(f"Failed to parse CSV file: {exc}") from exc
    elif source_type in {SourceType.AUDIO, SourceType.VIDEO, SourceType.IMAGE}:
        if not content_bytes:
            raise IngestionError(f"Uploaded media file '{filename}' is empty.")
        transcriber = media_transcriber or transcribe_media_with_gemini
        try:
            raw_text = transcriber(filename, content_bytes, source_type)
        except Exception as exc:
            raise IngestionError(f"Failed to transcribe '{filename}': {exc}") from exc
    else:
        try:
            raw_text = content_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raw_text = content_bytes.decode("utf-8", errors="replace")

    canonical_text = normalize_canonical_text(raw_text)
    if not canonical_text:
        raise IngestionError(f"Document '{filename}' is empty after extraction.")

    return ExtractedDocument(
        source_type=source_type,
        canonical_text=canonical_text,
        sha256=compute_sha256(canonical_text),
        page_spans=(),
    )


__all__ = [
    "ExtractedDocument",
    "IngestionError",
    "MEDIA_MIME_TYPES",
    "PageSpan",
    "ScannedPDFError",
    "UnsupportedFileTypeError",
    "compute_sha256",
    "detect_source_type",
    "extract_document",
    "extract_pdf_text",
    "extract_pptx_document",
    "normalize_canonical_text",
]
