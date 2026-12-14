"""Atomic embedded SQLite store (relational metadata + FTS5 BM25 + dense vectors)."""

from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

import numpy as np

from app.models import (
    AuditRunArtifact,
    DocumentRecord,
    DocumentSummary,
    NoteRecord,
    SourceType,
    SpanChunk,
    WorkspaceRecord,
)

_FTS_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")


@dataclass(frozen=True)
class RankedChunkHit:
    chunk_id: str
    doc_id: str
    doc_title: str
    start_char: int
    end_char: int
    text: str
    section_heading: Optional[str]
    page_num: Optional[int]
    score: float
    rank: int


def sanitize_fts5_query(raw_query: str) -> str:
    """Convert arbitrary user text into a safe FTS5 OR query."""
    tokens = _FTS_TOKEN_RE.findall(raw_query.lower())
    # Deduplicate preserving order
    seen: set[str] = set()
    unique_tokens: list[str] = []
    for tok in tokens:
        if tok not in seen:
            seen.add(tok)
            unique_tokens.append(tok)
    if not unique_tokens:
        return ""
    return " OR ".join(f'"{tok}"' for tok in unique_tokens)


class SQLiteStore:
    """Single-file SQLite persistence for workspaces, docs, chunks, FTS5, and embeddings."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA journal_mode = WAL;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS workspaces (
                    workspace_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS documents (
                    doc_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    canonical_text TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
                    UNIQUE (workspace_id, sha256)
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id TEXT PRIMARY KEY,
                    doc_id TEXT NOT NULL,
                    workspace_id TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    start_char INTEGER NOT NULL,
                    end_char INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    section_heading TEXT,
                    page_num INTEGER,
                    embedding BLOB NOT NULL,
                    embedding_dim INTEGER NOT NULL,
                    FOREIGN KEY (doc_id) REFERENCES documents(doc_id) ON DELETE CASCADE,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_chunks_workspace ON chunks(workspace_id);
                CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(doc_id);

                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    chunk_id UNINDEXED,
                    workspace_id UNINDEXED,
                    doc_id UNINDEXED,
                    text,
                    section_heading,
                    tokenize='porter unicode61'
                );

                CREATE TABLE IF NOT EXISTS audit_runs (
                    run_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    artifact_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_audit_runs_workspace ON audit_runs(workspace_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS notes (
                    note_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    claim_id TEXT,
                    doc_id TEXT,
                    quote TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_notes_workspace ON notes(workspace_id, created_at DESC);
                """
            )

    # === Workspaces ===

    def create_workspace(self, workspace: WorkspaceRecord) -> WorkspaceRecord:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO workspaces (workspace_id, name, description, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    workspace.workspace_id,
                    workspace.name,
                    workspace.description,
                    workspace.created_at.isoformat(),
                ),
            )
        return workspace

    def get_workspace(self, workspace_id: str) -> Optional[WorkspaceRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM workspaces WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchone()
        if not row:
            return None
        return WorkspaceRecord(
            workspace_id=row["workspace_id"],
            name=row["name"],
            description=row["description"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def list_workspaces(self) -> list[WorkspaceRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM workspaces ORDER BY created_at DESC"
            ).fetchall()
        return [
            WorkspaceRecord(
                workspace_id=r["workspace_id"],
                name=r["name"],
                description=r["description"],
                created_at=datetime.fromisoformat(r["created_at"]),
            )
            for r in rows
        ]

    # === Documents & Chunks ===

    def find_document_by_hash(self, workspace_id: str, sha256: str) -> Optional[DocumentSummary]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT d.doc_id, d.workspace_id, d.title, d.source_type, d.sha256,
                       LENGTH(d.canonical_text) AS char_count, d.created_at,
                       COUNT(c.chunk_id) AS chunk_count
                FROM documents d
                LEFT JOIN chunks c ON c.doc_id = d.doc_id
                WHERE d.workspace_id = ? AND d.sha256 = ?
                GROUP BY d.doc_id
                """,
                (workspace_id, sha256),
            ).fetchone()
        if not row:
            return None
        return DocumentSummary(
            doc_id=row["doc_id"],
            workspace_id=row["workspace_id"],
            title=row["title"],
            source_type=SourceType(row["source_type"]),
            sha256=row["sha256"],
            char_count=row["char_count"],
            chunk_count=row["chunk_count"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def save_document_with_chunks(
        self,
        document: DocumentRecord,
        chunks: list[SpanChunk],
        embeddings: np.ndarray,
    ) -> DocumentSummary:
        """Persist document, chunks, dense embeddings, and FTS5 entries atomically."""
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings lengths must match")

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (doc_id, workspace_id, title, source_type, canonical_text, sha256, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    document.doc_id,
                    document.workspace_id,
                    document.title,
                    document.source_type.value,
                    document.canonical_text,
                    document.sha256,
                    document.created_at.isoformat(),
                ),
            )

            for chunk, vec in zip(chunks, embeddings):
                vec_f32 = np.asarray(vec, dtype=np.float32)
                conn.execute(
                    """
                    INSERT INTO chunks (
                        chunk_id, doc_id, workspace_id, chunk_index,
                        start_char, end_char, text, section_heading, page_num,
                        embedding, embedding_dim
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        chunk.chunk_id,
                        chunk.doc_id,
                        chunk.workspace_id,
                        chunk.chunk_index,
                        chunk.start_char,
                        chunk.end_char,
                        chunk.text,
                        chunk.section_heading,
                        chunk.page_num,
                        vec_f32.tobytes(),
                        int(vec_f32.shape[0]),
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO chunks_fts (chunk_id, workspace_id, doc_id, text, section_heading)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        chunk.chunk_id,
                        chunk.workspace_id,
                        chunk.doc_id,
                        chunk.text,
                        chunk.section_heading or "",
                    ),
                )

        return DocumentSummary(
            doc_id=document.doc_id,
            workspace_id=document.workspace_id,
            title=document.title,
            source_type=document.source_type,
            sha256=document.sha256,
            char_count=len(document.canonical_text),
            chunk_count=len(chunks),
            created_at=document.created_at,
        )

    def get_document(self, doc_id: str) -> Optional[DocumentRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM documents WHERE doc_id = ?", (doc_id,)
            ).fetchone()
        if not row:
            return None
        return DocumentRecord(
            doc_id=row["doc_id"],
            workspace_id=row["workspace_id"],
            title=row["title"],
            source_type=SourceType(row["source_type"]),
            canonical_text=row["canonical_text"],
            sha256=row["sha256"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def list_documents(self, workspace_id: str) -> list[DocumentSummary]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT d.doc_id, d.workspace_id, d.title, d.source_type, d.sha256,
                       LENGTH(d.canonical_text) AS char_count, d.created_at,
                       COUNT(c.chunk_id) AS chunk_count
                FROM documents d
                LEFT JOIN chunks c ON c.doc_id = d.doc_id
                WHERE d.workspace_id = ?
                GROUP BY d.doc_id
                ORDER BY d.created_at DESC
                """,
                (workspace_id,),
            ).fetchall()
        return [
            DocumentSummary(
                doc_id=r["doc_id"],
                workspace_id=r["workspace_id"],
                title=r["title"],
                source_type=SourceType(r["source_type"]),
                sha256=r["sha256"],
                char_count=r["char_count"],
                chunk_count=r["chunk_count"],
                created_at=datetime.fromisoformat(r["created_at"]),
            )
            for r in rows
        ]

    def get_document_chunks(self, doc_id: str) -> list[SpanChunk]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM chunks WHERE doc_id = ? ORDER BY chunk_index ASC",
                (doc_id,),
            ).fetchall()
        return [
            SpanChunk(
                chunk_id=r["chunk_id"],
                doc_id=r["doc_id"],
                workspace_id=r["workspace_id"],
                chunk_index=r["chunk_index"],
                start_char=r["start_char"],
                end_char=r["end_char"],
                text=r["text"],
                section_heading=r["section_heading"],
                page_num=r["page_num"],
            )
            for r in rows
        ]

    def delete_document(self, workspace_id: str, doc_id: str) -> bool:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM chunks_fts WHERE workspace_id = ? AND doc_id = ?",
                (workspace_id, doc_id),
            )
            cur = conn.execute(
                "DELETE FROM documents WHERE workspace_id = ? AND doc_id = ?",
                (workspace_id, doc_id),
            )
        return cur.rowcount > 0

    # === Retrieval Channels ===

    def search_bm25(
        self,
        workspace_id: str,
        query: str,
        limit: int = 24,
        doc_ids: Optional[list[str]] = None,
    ) -> list[RankedChunkHit]:
        """Search workspace chunks using native SQLite FTS5 BM25 ranking."""
        fts_query = sanitize_fts5_query(query)
        if not fts_query:
            return []

        sql = """
            SELECT c.chunk_id, c.doc_id, d.title AS doc_title,
                   c.start_char, c.end_char, c.text, c.section_heading, c.page_num,
                   bm25(chunks_fts) AS bm25_score
            FROM chunks_fts
            JOIN chunks c ON c.chunk_id = chunks_fts.chunk_id
            JOIN documents d ON d.doc_id = c.doc_id
            WHERE chunks_fts MATCH ? AND c.workspace_id = ?
        """
        params: list[object] = [fts_query, workspace_id]
        if doc_ids:
            placeholders = ",".join("?" for _ in doc_ids)
            sql += f" AND c.doc_id IN ({placeholders})"
            params.extend(doc_ids)

        sql += " ORDER BY bm25_score ASC LIMIT ?"
        params.append(limit)

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()

        hits: list[RankedChunkHit] = []
        for idx, row in enumerate(rows, start=1):
            hits.append(
                RankedChunkHit(
                    chunk_id=row["chunk_id"],
                    doc_id=row["doc_id"],
                    doc_title=row["doc_title"],
                    start_char=row["start_char"],
                    end_char=row["end_char"],
                    text=row["text"],
                    section_heading=row["section_heading"],
                    page_num=row["page_num"],
                    # SQLite bm25() returns negative scores (more negative = better)
                    score=-float(row["bm25_score"]),
                    rank=idx,
                )
            )
        return hits

    def search_dense(
        self,
        workspace_id: str,
        query_vector: np.ndarray,
        limit: int = 24,
        doc_ids: Optional[list[str]] = None,
    ) -> list[RankedChunkHit]:
        """Exact vectorized cosine similarity search over embedded float32 vectors."""
        sql = """
            SELECT c.chunk_id, c.doc_id, d.title AS doc_title,
                   c.start_char, c.end_char, c.text, c.section_heading, c.page_num,
                   c.embedding, c.embedding_dim
            FROM chunks c
            JOIN documents d ON d.doc_id = c.doc_id
            WHERE c.workspace_id = ?
        """
        params: list[object] = [workspace_id]
        if doc_ids:
            placeholders = ",".join("?" for _ in doc_ids)
            sql += f" AND c.doc_id IN ({placeholders})"
            params.extend(doc_ids)

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()

        if not rows:
            return []

        q = np.asarray(query_vector, dtype=np.float32)
        q_norm = float(np.linalg.norm(q))
        if q_norm > 0.0:
            q = q / q_norm

        vectors: list[np.ndarray] = []
        valid_rows: list[sqlite3.Row] = []
        for row in rows:
            if row["embedding_dim"] != q.shape[0]:
                continue
            vec = np.frombuffer(row["embedding"], dtype=np.float32)
            vectors.append(vec)
            valid_rows.append(row)

        if not valid_rows:
            return []

        matrix = np.vstack(vectors)
        sims = matrix @ q
        top_count = min(limit, len(valid_rows))
        top_indices = np.argsort(-sims)[:top_count]

        hits: list[RankedChunkHit] = []
        for rank_idx, row_idx in enumerate(top_indices, start=1):
            row = valid_rows[int(row_idx)]
            hits.append(
                RankedChunkHit(
                    chunk_id=row["chunk_id"],
                    doc_id=row["doc_id"],
                    doc_title=row["doc_title"],
                    start_char=row["start_char"],
                    end_char=row["end_char"],
                    text=row["text"],
                    section_heading=row["section_heading"],
                    page_num=row["page_num"],
                    score=float(sims[int(row_idx)]),
                    rank=rank_idx,
                )
            )
        return hits

    # === Audit Run Artifacts ===

    def save_audit_run(self, artifact: AuditRunArtifact) -> AuditRunArtifact:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO audit_runs (run_id, workspace_id, mode, artifact_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    artifact.run_id,
                    artifact.workspace_id,
                    artifact.mode.value,
                    artifact.model_dump_json(),
                    artifact.created_at.isoformat(),
                ),
            )
        return artifact

    def get_audit_run(self, run_id: str) -> Optional[AuditRunArtifact]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT artifact_json FROM audit_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        if not row:
            return None
        return AuditRunArtifact.model_validate_json(row["artifact_json"])

    def list_audit_runs(self, workspace_id: str, limit: int = 25) -> list[AuditRunArtifact]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT artifact_json FROM audit_runs
                WHERE workspace_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (workspace_id, limit),
            ).fetchall()
        return [AuditRunArtifact.model_validate_json(r["artifact_json"]) for r in rows]

    # === Second Brain Pinned Notes ===

    def create_note(self, note: NoteRecord) -> NoteRecord:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO notes (note_id, workspace_id, title, content, claim_id, doc_id, quote, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    note.note_id,
                    note.workspace_id,
                    note.title,
                    note.content,
                    note.claim_id,
                    note.doc_id,
                    note.quote,
                    note.created_at.isoformat(),
                ),
            )
        return note

    def list_notes(self, workspace_id: str, limit: int = 50) -> list[NoteRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM notes
                WHERE workspace_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (workspace_id, limit),
            ).fetchall()
        return [
            NoteRecord(
                note_id=r["note_id"],
                workspace_id=r["workspace_id"],
                title=r["title"],
                content=r["content"],
                claim_id=r["claim_id"],
                doc_id=r["doc_id"],
                quote=r["quote"],
                created_at=datetime.fromisoformat(r["created_at"]),
            )
            for r in rows
        ]

    def delete_note(self, workspace_id: str, note_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM notes WHERE workspace_id = ? AND note_id = ?",
                (workspace_id, note_id),
            )
        return cur.rowcount > 0
