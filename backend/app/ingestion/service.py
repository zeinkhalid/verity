"""Zero-LLM document ingestion orchestrator."""

from __future__ import annotations

from app.config import Settings, settings as default_settings
from app.ingestion.chunker import chunk_canonical_text
from app.ingestion.normalizer import (
    ExtractedDocument,
    compute_sha256,
    extract_document,
    normalize_canonical_text,
)
from app.models import DocumentRecord, IngestResponse, SourceType
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import Embedder


class IngestionService:
    """Handles deterministic extraction, chunking, embedding, and atomic storage."""

    def __init__(
        self,
        store: SQLiteStore,
        embedder: Embedder,
        config: Settings = default_settings,
    ) -> None:
        self.store = store
        self.embedder = embedder
        self.config = config

    def ingest_file(
        self,
        workspace_id: str,
        filename: str,
        content_bytes: bytes,
        title: str | None = None,
    ) -> IngestResponse:
        extracted = extract_document(filename=filename, content_bytes=content_bytes)
        return self._ingest_extracted(
            workspace_id=workspace_id,
            title=title or filename,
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
