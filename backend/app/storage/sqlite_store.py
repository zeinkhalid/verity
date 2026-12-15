"""Atomic embedded SQLite store (relational metadata + FTS5 BM25 + dense vectors)."""

from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Optional

import numpy as np

from app.models import (
    AuditRunArtifact,
    DocumentRecord,
    DocumentSummary,
    FlashcardRecord,
    NoteRecord,
    QuizSet,
    SourceType,
    SpanChunk,
    UserRecord,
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


def compute_sm2_schedule(
    *,
    repetitions: int,
    interval_days: float,
    ease_factor: float,
    rating: str,
    now: Optional[datetime] = None,
) -> tuple[int, float, float, datetime, bool]:
    """Compute next SM-2 spaced-repetition state for ratings: again | hard | good | easy."""
    ts = now or datetime.now(timezone.utc)
    r = rating.strip().lower()
    ef = max(1.3, min(3.5, float(ease_factor or 2.5)))
    reps = max(0, int(repetitions or 0))
    ivl = max(0.0, float(interval_days or 0.0))

    if r == "again":
        new_reps = 0
        new_ivl = 0.0
        new_ef = round(max(1.3, ef - 0.20), 2)
        next_due = ts + timedelta(minutes=10)
        mastered = False
    elif r == "hard":
        new_reps = reps + 1
        new_ivl = 1.0 if reps == 0 else round(max(1.0, ivl * 1.2), 1)
        new_ef = round(max(1.3, ef - 0.15), 2)
        next_due = ts + timedelta(days=new_ivl)
        mastered = False
    elif r == "easy":
        new_reps = reps + 1
        new_ivl = 4.0 if reps == 0 else round(max(4.0, ivl * ef * 1.3), 1)
        new_ef = round(min(3.0, ef + 0.15), 2)
        next_due = ts + timedelta(days=new_ivl)
        mastered = True
    else:  # "good"
        new_reps = reps + 1
        if reps == 0:
            new_ivl = 1.0
        elif reps == 1:
            new_ivl = 6.0
        else:
            new_ivl = round(max(1.0, ivl * ef), 1)
        new_ef = round(ef, 2)
        next_due = ts + timedelta(days=new_ivl)
        mastered = new_reps >= 2

    return new_reps, new_ivl, new_ef, next_due, mastered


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
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS workspaces (
                    workspace_id TEXT PRIMARY KEY,
                    owner_id TEXT,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (owner_id) REFERENCES users(user_id) ON DELETE CASCADE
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

                CREATE TABLE IF NOT EXISTS quizzes (
                    quiz_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    quiz_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_quizzes_workspace ON quizzes(workspace_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS flashcards (
                    card_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    front TEXT NOT NULL,
                    back TEXT NOT NULL,
                    mastered INTEGER NOT NULL DEFAULT 0,
                    repetitions INTEGER NOT NULL DEFAULT 0,
                    interval_days REAL NOT NULL DEFAULT 0.0,
                    ease_factor REAL NOT NULL DEFAULT 2.5,
                    next_review_at TEXT,
                    source_doc_id TEXT NOT NULL,
                    source_doc_title TEXT NOT NULL,
                    start_char INTEGER NOT NULL,
                    end_char INTEGER NOT NULL,
                    source_quote TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_flashcards_workspace ON flashcards(workspace_id, created_at DESC);
                """
            )
            # Safe schema migration for existing DBs created before auth / SM-2
            cols = {
                r["name"]
                for r in conn.execute("PRAGMA table_info(workspaces)").fetchall()
            }
            if "owner_id" not in cols:
                conn.execute("ALTER TABLE workspaces ADD COLUMN owner_id TEXT")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_workspaces_owner ON workspaces(owner_id, created_at DESC)"
            )

            fc_cols = {
                r["name"]
                for r in conn.execute("PRAGMA table_info(flashcards)").fetchall()
            }
            if "repetitions" not in fc_cols:
                conn.execute("ALTER TABLE flashcards ADD COLUMN repetitions INTEGER NOT NULL DEFAULT 0")
            if "interval_days" not in fc_cols:
                conn.execute("ALTER TABLE flashcards ADD COLUMN interval_days REAL NOT NULL DEFAULT 0.0")
            if "ease_factor" not in fc_cols:
                conn.execute("ALTER TABLE flashcards ADD COLUMN ease_factor REAL NOT NULL DEFAULT 2.5")
            if "next_review_at" not in fc_cols:
                conn.execute("ALTER TABLE flashcards ADD COLUMN next_review_at TEXT")

    # === Users ===

    def create_user(self, user: UserRecord) -> UserRecord:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (user_id, name, email, password_hash, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    user.user_id,
                    user.name,
                    user.email.strip().lower(),
                    user.password_hash,
                    user.created_at.isoformat(),
                ),
            )
        return user

    def get_user_by_email(self, email: str) -> Optional[UserRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE email = ?",
                (email.strip().lower(),),
            ).fetchone()
        if not row:
            return None
        return UserRecord(
            user_id=row["user_id"],
            name=row["name"],
            email=row["email"],
            password_hash=row["password_hash"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def get_user_by_id(self, user_id: str) -> Optional[UserRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if not row:
            return None
        return UserRecord(
            user_id=row["user_id"],
            name=row["name"],
            email=row["email"],
            password_hash=row["password_hash"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    # === Workspaces ===

    def create_workspace(self, workspace: WorkspaceRecord) -> WorkspaceRecord:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO workspaces (workspace_id, owner_id, name, description, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    workspace.workspace_id,
                    workspace.owner_id,
                    workspace.name,
                    workspace.description,
                    workspace.created_at.isoformat(),
                ),
            )
        return workspace

    def get_workspace(
        self, workspace_id: str, *, owner_id: Optional[str] = None
    ) -> Optional[WorkspaceRecord]:
        sql = "SELECT * FROM workspaces WHERE workspace_id = ?"
        params: list[object] = [workspace_id]
        if owner_id is not None:
            sql += " AND owner_id = ?"
            params.append(owner_id)
        with self._connect() as conn:
            row = conn.execute(sql, params).fetchone()
        if not row:
            return None
        return WorkspaceRecord(
            workspace_id=row["workspace_id"],
            owner_id=row["owner_id"],
            name=row["name"],
            description=row["description"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def list_workspaces(self, *, owner_id: Optional[str] = None) -> list[WorkspaceRecord]:
        sql = "SELECT * FROM workspaces"
        params: list[object] = []
        if owner_id is not None:
            sql += " WHERE owner_id = ?"
            params.append(owner_id)
        sql += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            WorkspaceRecord(
                workspace_id=r["workspace_id"],
                owner_id=r["owner_id"],
                name=r["name"],
                description=r["description"],
                created_at=datetime.fromisoformat(r["created_at"]),
            )
            for r in rows
        ]

    def delete_workspace(
        self, workspace_id: str, *, owner_id: Optional[str] = None
    ) -> bool:
        with self._connect() as conn:
            if owner_id is not None:
                row = conn.execute(
                    "SELECT workspace_id FROM workspaces WHERE workspace_id = ? AND owner_id = ?",
                    (workspace_id, owner_id),
                ).fetchone()
                if not row:
                    return False
            conn.execute(
                "DELETE FROM chunks_fts WHERE workspace_id = ?",
                (workspace_id,),
            )
            cur = conn.execute(
                "DELETE FROM workspaces WHERE workspace_id = ?",
                (workspace_id,),
            )
        return cur.rowcount > 0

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

    # === Practice Quizzes ===

    def save_quiz(self, quiz: QuizSet) -> QuizSet:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO quizzes (quiz_id, workspace_id, quiz_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    quiz.quiz_id,
                    quiz.workspace_id,
                    quiz.model_dump_json(),
                    quiz.created_at.isoformat(),
                ),
            )
        return quiz

    def list_quizzes(self, workspace_id: str, limit: int = 10) -> list[QuizSet]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT quiz_json FROM quizzes
                WHERE workspace_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (workspace_id, limit),
            ).fetchall()
        return [QuizSet.model_validate_json(r["quiz_json"]) for r in rows]

    # === Active-Recall Flashcards (SM-2 Spaced Repetition) ===

    @staticmethod
    def _row_to_flashcard(r: sqlite3.Row) -> FlashcardRecord:
        next_rev = r["next_review_at"]
        return FlashcardRecord(
            card_id=r["card_id"],
            workspace_id=r["workspace_id"],
            front=r["front"],
            back=r["back"],
            mastered=bool(r["mastered"]),
            repetitions=int(r["repetitions"] or 0),
            interval_days=float(r["interval_days"] or 0.0),
            ease_factor=float(r["ease_factor"] or 2.5),
            next_review_at=datetime.fromisoformat(next_rev) if next_rev else None,
            source_doc_id=r["source_doc_id"],
            source_doc_title=r["source_doc_title"],
            start_char=r["start_char"],
            end_char=r["end_char"],
            source_quote=r["source_quote"],
            created_at=datetime.fromisoformat(r["created_at"]),
        )

    def save_flashcards(self, cards: list[FlashcardRecord]) -> list[FlashcardRecord]:
        with self._connect() as conn:
            for card in cards:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO flashcards (
                        card_id, workspace_id, front, back, mastered,
                        repetitions, interval_days, ease_factor, next_review_at,
                        source_doc_id, source_doc_title, start_char, end_char,
                        source_quote, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        card.card_id,
                        card.workspace_id,
                        card.front,
                        card.back,
                        1 if card.mastered else 0,
                        card.repetitions,
                        card.interval_days,
                        card.ease_factor,
                        card.next_review_at.isoformat() if card.next_review_at else None,
                        card.source_doc_id,
                        card.source_doc_title,
                        card.start_char,
                        card.end_char,
                        card.source_quote,
                        card.created_at.isoformat(),
                    ),
                )
        return cards

    def list_flashcards(self, workspace_id: str, limit: int = 100) -> list[FlashcardRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM flashcards
                WHERE workspace_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (workspace_id, limit),
            ).fetchall()
        return [self._row_to_flashcard(r) for r in rows]

    def update_flashcard_mastered(
        self, workspace_id: str, card_id: str, mastered: bool
    ) -> Optional[FlashcardRecord]:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE flashcards SET mastered = ? WHERE workspace_id = ? AND card_id = ?",
                (1 if mastered else 0, workspace_id, card_id),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM flashcards WHERE workspace_id = ? AND card_id = ?",
                (workspace_id, card_id),
            ).fetchone()
        return self._row_to_flashcard(row) if row else None

    def review_flashcard(
        self, workspace_id: str, card_id: str, rating: str
    ) -> Optional[FlashcardRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM flashcards WHERE workspace_id = ? AND card_id = ?",
                (workspace_id, card_id),
            ).fetchone()
            if not row:
                return None
            reps, ivl, ef, next_due, mastered = compute_sm2_schedule(
                repetitions=int(row["repetitions"] or 0),
                interval_days=float(row["interval_days"] or 0.0),
                ease_factor=float(row["ease_factor"] or 2.5),
                rating=rating,
            )
            conn.execute(
                """
                UPDATE flashcards
                SET mastered = ?, repetitions = ?, interval_days = ?, ease_factor = ?, next_review_at = ?
                WHERE workspace_id = ? AND card_id = ?
                """,
                (
                    1 if mastered else 0,
                    reps,
                    ivl,
                    ef,
                    next_due.isoformat(),
                    workspace_id,
                    card_id,
                ),
            )
            updated = conn.execute(
                "SELECT * FROM flashcards WHERE workspace_id = ? AND card_id = ?",
                (workspace_id, card_id),
            ).fetchone()
        return self._row_to_flashcard(updated) if updated else None

    def delete_flashcard(self, workspace_id: str, card_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM flashcards WHERE workspace_id = ? AND card_id = ?",
                (workspace_id, card_id),
            )
        return cur.rowcount > 0
