"""Multimodal document, media transcription, and URL ingestion orchestrator."""

from __future__ import annotations

from typing import Callable, Optional

from app.config import Settings, settings as default_settings
from app.ingestion.chunker import chunk_canonical_text
from app.ingestion.multimodal import (
    MediaTranscriber,
    extract_web_article,
    extract_youtube_transcript,
    extract_youtube_video_id,
)
from app.ingestion.normalizer import (
    ExtractedDocument,
    IngestionError,
    compute_sha256,
    extract_document,
    normalize_canonical_text,
)
from app.models import DocumentRecord, IngestResponse, SourceType
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import Embedder

UrlExtractor = Callable[[str, Optional[str]], tuple[SourceType, str, str]]


def _default_url_extractor(url: str, title: Optional[str]) -> tuple[SourceType, str, str]:
    if extract_youtube_video_id(url):
        resolved_title, text = extract_youtube_transcript(url, title=title)
        return SourceType.YOUTUBE, resolved_title, text
    resolved_title, text = extract_web_article(url, title=title)
    return SourceType.WEB, resolved_title, text


class IngestionService:
    """Handles extraction, transcription, chunking, embedding, and atomic storage."""

    def __init__(
        self,
        store: SQLiteStore,
        embedder: Embedder,
        config: Settings = default_settings,
        media_transcriber: Optional[MediaTranscriber] = None,
        url_extractor: Optional[UrlExtractor] = None,
    ) -> None:
        self.store = store
        self.embedder = embedder
        self.config = config
        self.media_transcriber = media_transcriber
        self.url_extractor = url_extractor or _default_url_extractor

    def ingest_file(
        self,
        workspace_id: str,
        filename: str,
        content_bytes: bytes,
        title: str | None = None,
    ) -> IngestResponse:
        extracted = extract_document(
            filename=filename,
            content_bytes=content_bytes,
            media_transcriber=self.media_transcriber,
        )
        return self._ingest_extracted(
            workspace_id=workspace_id,
            title=title or filename,
            extracted=extracted,
        )

    def ingest_url(
        self,
        workspace_id: str,
        url: str,
        title: str | None = None,
    ) -> IngestResponse:
        try:
            source_type, resolved_title, raw_text = self.url_extractor(url.strip(), title)
        except Exception as exc:
            raise IngestionError(f"Failed to import URL: {exc}") from exc

        canonical = normalize_canonical_text(raw_text)
        if not canonical:
            raise IngestionError("Imported URL contained no extractable text.")

        extracted = ExtractedDocument(
            source_type=source_type,
            canonical_text=canonical,
            sha256=compute_sha256(canonical),
            page_spans=(),
        )
        return self._ingest_extracted(
            workspace_id=workspace_id,
            title=resolved_title,
            extracted=extracted,
        )

    def ingest_text(
        self,
        workspace_id: str,
        title: str,
        content: str,
        source_type: SourceType = SourceType.MD,
    ) -> IngestResponse:
        canonical = normalize_canonical_text(content)
        if not canonical:
            raise ValueError("Document content is empty after normalization.")
        extracted = ExtractedDocument(
            source_type=source_type,
            canonical_text=canonical,
            sha256=compute_sha256(canonical),
            page_spans=(),
        )
        return self._ingest_extracted(
            workspace_id=workspace_id,
            title=title,
            extracted=extracted,
        )

    def _ingest_extracted(
        self,
        *,
        workspace_id: str,
        title: str,
        extracted: ExtractedDocument,
    ) -> IngestResponse:
        existing = self.store.find_document_by_hash(workspace_id, extracted.sha256)
        if existing is not None:
            return IngestResponse(document=existing, duplicate=True)

        doc = DocumentRecord(
            workspace_id=workspace_id,
            title=title,
            source_type=extracted.source_type,
            canonical_text=extracted.canonical_text,
            sha256=extracted.sha256,
        )

        chunks = chunk_canonical_text(
            doc_id=doc.doc_id,
            workspace_id=workspace_id,
            canonical_text=doc.canonical_text,
            target_chars=self.config.chunk_target_chars,
            max_chars=self.config.chunk_max_chars,
            overlap_sentences=self.config.chunk_overlap_sentences,
            page_spans=extracted.page_spans,
        )

        embeddings = self.embedder.embed_documents([c.text for c in chunks])
        summary = self.store.save_document_with_chunks(
            document=doc,
            chunks=chunks,
            embeddings=embeddings,
        )
        return IngestResponse(document=summary, duplicate=False)
