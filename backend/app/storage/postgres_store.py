"""Persistent PostgreSQL store for cloud deployments (Neon Free Tier, Render Postgres, Supabase).

Implements the exact same storage contract as SQLiteStore:
- Native PostgreSQL tsvector + GIN full-text ranking (BM25/ts_rank_cd equivalent)
- Exact-offset chunk storage + BYTEA float32 NumPy dense vector cosine retrieval (no extensions required)
- Full ACID durability across Render restarts and redeploys
"""

from __future__ import annotations

import logging
import re
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator, Optional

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
from app.storage.sqlite_store import RankedChunkHit, compute_sm2_schedule

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+")


def sanitize_pg_tsquery(raw_query: str) -> str:
    """Convert arbitrary user text into a safe PostgreSQL OR tsquery ('tok1 | tok2')."""
    tokens = _TOKEN_RE.findall(raw_query.lower())
    seen: set[str] = set()
    unique: list[str] = []
    for tok in tokens:
        if tok not in seen:
            seen.add(tok)
            unique.append(tok)
    return " | ".join(unique)


class PostgresStore:
    """PostgreSQL drop-in persistence backend matching SQLiteStore."""

    backend_name = "postgres"

    def __init__(self, database_url: str) -> None:
        url = database_url.strip()
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://") :]
        self.database_url = url
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[Any]:
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(self.database_url, row_factory=dict_row)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        statements = [
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS workspaces (
                workspace_id TEXT PRIMARY KEY,
                owner_id TEXT REFERENCES users(user_id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_workspaces_owner ON workspaces(owner_id, created_at DESC)",
            """
            CREATE TABLE IF NOT EXISTS documents (
                doc_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                source_type TEXT NOT NULL,
                canonical_text TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE (workspace_id, sha256)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS chunks (
                chunk_id TEXT PRIMARY KEY,
                doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
                workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
                chunk_index INTEGER NOT NULL,
                start_char INTEGER NOT NULL,
                end_char INTEGER NOT NULL,
                text TEXT NOT NULL,
                section_heading TEXT,
                page_num INTEGER,
                embedding BYTEA NOT NULL,
                embedding_dim INTEGER NOT NULL,
                search_vec TSVECTOR GENERATED ALWAYS AS (
                    to_tsvector('english', coalesce(text, '') || ' ' || coalesce(section_heading, ''))
                ) STORED
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_chunks_workspace ON chunks(workspace_id)",
            "CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(doc_id)",
            "CREATE INDEX IF NOT EXISTS idx_chunks_search_vec ON chunks USING GIN (search_vec)",
            """
            CREATE TABLE IF NOT EXISTS audit_runs (
                run_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
                mode TEXT NOT NULL,
                artifact_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_audit_runs_workspace ON audit_runs(workspace_id, created_at DESC)",
            """
            CREATE TABLE IF NOT EXISTS notes (
                note_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                claim_id TEXT,
                doc_id TEXT,
                quote TEXT,
                created_at TEXT NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_notes_workspace ON notes(workspace_id, created_at DESC)",
            """
            CREATE TABLE IF NOT EXISTS quizzes (
                quiz_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
                quiz_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_quizzes_workspace ON quizzes(workspace_id, created_at DESC)",
            """
            CREATE TABLE IF NOT EXISTS flashcards (
                card_id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL REFERENCES workspaces(workspace_id) ON DELETE CASCADE,
                front TEXT NOT NULL,
                back TEXT NOT NULL,
                mastered INTEGER NOT NULL DEFAULT 0,
                repetitions INTEGER NOT NULL DEFAULT 0,
                interval_days DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                ease_factor DOUBLE PRECISION NOT NULL DEFAULT 2.5,
                next_review_at TEXT,
                source_doc_id TEXT NOT NULL,
                source_doc_title TEXT NOT NULL,
                start_char INTEGER NOT NULL,
                end_char INTEGER NOT NULL,
                source_quote TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_flashcards_workspace ON flashcards(workspace_id, created_at DESC)",
            # Idempotent SM-2 column migrations
            "ALTER TABLE flashcards ADD COLUMN IF NOT EXISTS repetitions INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE flashcards ADD COLUMN IF NOT EXISTS interval_days DOUBLE PRECISION NOT NULL DEFAULT 0.0",
            "ALTER TABLE flashcards ADD COLUMN IF NOT EXISTS ease_factor DOUBLE PRECISION NOT NULL DEFAULT 2.5",
            "ALTER TABLE flashcards ADD COLUMN IF NOT EXISTS next_review_at TEXT",
        ]
        with self._connect() as conn:
            for stmt in statements:
                conn.execute(stmt)

    # === Users ===

    def create_user(self, user: UserRecord) -> UserRecord:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (user_id, name, email, password_hash, created_at)
                VALUES (%s, %s, %s, %s, %s)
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
                "SELECT * FROM users WHERE email = %s",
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
                "SELECT * FROM users WHERE user_id = %s",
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
                VALUES (%s, %s, %s, %s, %s)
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
        with self._connect() as conn:
            if owner_id is not None:
                row = conn.execute(
                    "SELECT * FROM workspaces WHERE workspace_id = %s AND owner_id = %s",
                    (workspace_id, owner_id),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM workspaces WHERE workspace_id = %s",
                    (workspace_id,),
                ).fetchone()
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
        with self._connect() as conn:
            if owner_id is not None:
                rows = conn.execute(
                    "SELECT * FROM workspaces WHERE owner_id = %s ORDER BY created_at DESC",
                    (owner_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM workspaces ORDER BY created_at DESC"
                ).fetchall()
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
                cur = conn.execute(
                    "DELETE FROM workspaces WHERE workspace_id = %s AND owner_id = %s",
                    (workspace_id, owner_id),
                )
            else:
                cur = conn.execute(
                    "DELETE FROM workspaces WHERE workspace_id = %s",
                    (workspace_id,),
                )
        return (cur.rowcount or 0) > 0

    # === Documents & Chunks ===

    def find_document_by_hash(
        self, workspace_id: str, sha256: str
    ) -> Optional[DocumentSummary]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT d.doc_id, d.workspace_id, d.title, d.source_type, d.sha256,
                       LENGTH(d.canonical_text) AS char_count, d.created_at,
                       COUNT(c.chunk_id) AS chunk_count
                FROM documents d
                LEFT JOIN chunks c ON c.doc_id = d.doc_id
                WHERE d.workspace_id = %s AND d.sha256 = %s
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
        if len(chunks) != len(embeddings):
            raise ValueError("chunks and embeddings lengths must match")

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (doc_id, workspace_id, title, source_type, canonical_text, sha256, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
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
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
                "SELECT * FROM documents WHERE doc_id = %s", (doc_id,)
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
                WHERE d.workspace_id = %s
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
                "SELECT * FROM chunks WHERE doc_id = %s ORDER BY chunk_index ASC",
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
            cur = conn.execute(
                "DELETE FROM documents WHERE workspace_id = %s AND doc_id = %s",
                (workspace_id, doc_id),
            )
        return (cur.rowcount or 0) > 0

    # === Retrieval Channels ===

    def search_bm25(
        self,
        workspace_id: str,
        query: str,
        limit: int = 24,
        doc_ids: Optional[list[str]] = None,
    ) -> list[RankedChunkHit]:
        ts_query = sanitize_pg_tsquery(query)
        if not ts_query:
            return []

        sql = """
            SELECT c.chunk_id, c.doc_id, d.title AS doc_title,
                   c.start_char, c.end_char, c.text, c.section_heading, c.page_num,
                   ts_rank_cd(c.search_vec, to_tsquery('english', %s)) AS rank_score
            FROM chunks c
            JOIN documents d ON d.doc_id = c.doc_id
            WHERE c.workspace_id = %s
              AND c.search_vec @@ to_tsquery('english', %s)
        """
        params: list[object] = [ts_query, workspace_id, ts_query]
        if doc_ids:
            sql += " AND c.doc_id = ANY(%s)"
            params.append(doc_ids)
        sql += " ORDER BY rank_score DESC LIMIT %s"
        params.append(limit)

        with self._connect() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()

        return [
            RankedChunkHit(
                chunk_id=r["chunk_id"],
                doc_id=r["doc_id"],
                doc_title=r["doc_title"],
                start_char=r["start_char"],
                end_char=r["end_char"],
                text=r["text"],
                section_heading=r["section_heading"],
                page_num=r["page_num"],
                score=float(r["rank_score"]),
                rank=idx,
            )
            for idx, r in enumerate(rows, start=1)
        ]

    def search_dense(
        self,
        workspace_id: str,
        query_vector: np.ndarray,
        limit: int = 24,
        doc_ids: Optional[list[str]] = None,
    ) -> list[RankedChunkHit]:
        q = np.asarray(query_vector, dtype=np.float32)
        q_norm = float(np.linalg.norm(q))
        if q_norm == 0.0:
            return []
        q = q / q_norm

        sql = """
            SELECT c.chunk_id, c.doc_id, d.title AS doc_title,
                   c.start_char, c.end_char, c.text, c.section_heading, c.page_num,
                   c.embedding, c.embedding_dim
            FROM chunks c
            JOIN documents d ON d.doc_id = c.doc_id
            WHERE c.workspace_id = %s
        """
        params: list[object] = [workspace_id]
        if doc_ids:
            sql += " AND c.doc_id = ANY(%s)"
            params.append(doc_ids)

        with self._connect() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()

        if not rows:
            return []

        scored: list[tuple[float, dict[str, Any]]] = []
        for r in rows:
            if int(r["embedding_dim"]) != int(q.shape[0]):
                continue
            vec = np.frombuffer(bytes(r["embedding"]), dtype=np.float32)
            v_norm = float(np.linalg.norm(vec))
            if v_norm == 0.0:
                continue
            sim = float(np.dot(q, vec) / v_norm)
            scored.append((sim, r))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            RankedChunkHit(
                chunk_id=r["chunk_id"],
                doc_id=r["doc_id"],
                doc_title=r["doc_title"],
                start_char=r["start_char"],
                end_char=r["end_char"],
                text=r["text"],
                section_heading=r["section_heading"],
                page_num=r["page_num"],
                score=sim,
                rank=idx,
            )
            for idx, (sim, r) in enumerate(scored[:limit], start=1)
        ]

    # === Audit Runs ===

    def save_audit_run(self, artifact: AuditRunArtifact) -> AuditRunArtifact:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_runs (run_id, workspace_id, mode, artifact_json, created_at)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (run_id) DO UPDATE SET
                    artifact_json = EXCLUDED.artifact_json,
                    created_at = EXCLUDED.created_at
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
                "SELECT artifact_json FROM audit_runs WHERE run_id = %s",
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
                WHERE workspace_id = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (workspace_id, limit),
            ).fetchall()
        return [AuditRunArtifact.model_validate_json(r["artifact_json"]) for r in rows]

    # === Notes ===

    def create_note(self, note: NoteRecord) -> NoteRecord:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO notes (note_id, workspace_id, title, content, claim_id, doc_id, quote, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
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
                WHERE workspace_id = %s
                ORDER BY created_at DESC
                LIMIT %s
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
                "DELETE FROM notes WHERE workspace_id = %s AND note_id = %s",
                (workspace_id, note_id),
            )
        return (cur.rowcount or 0) > 0

    # === Quizzes ===

    def save_quiz(self, quiz: QuizSet) -> QuizSet:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO quizzes (quiz_id, workspace_id, quiz_json, created_at)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (quiz_id) DO UPDATE SET
                    quiz_json = EXCLUDED.quiz_json,
                    created_at = EXCLUDED.created_at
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
                WHERE workspace_id = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (workspace_id, limit),
            ).fetchall()
        return [QuizSet.model_validate_json(r["quiz_json"]) for r in rows]

    # === Flashcards (SM-2 Spaced Repetition) ===

    @staticmethod
    def _row_to_flashcard(r: dict[str, Any]) -> FlashcardRecord:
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
                    INSERT INTO flashcards (
                        card_id, workspace_id, front, back, mastered,
                        repetitions, interval_days, ease_factor, next_review_at,
                        source_doc_id, source_doc_title, start_char, end_char,
                        source_quote, created_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (card_id) DO UPDATE SET
                        front = EXCLUDED.front,
                        back = EXCLUDED.back,
                        mastered = EXCLUDED.mastered,
                        repetitions = EXCLUDED.repetitions,
                        interval_days = EXCLUDED.interval_days,
                        ease_factor = EXCLUDED.ease_factor,
                        next_review_at = EXCLUDED.next_review_at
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
                WHERE workspace_id = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (workspace_id, limit),
            ).fetchall()
        return [self._row_to_flashcard(r) for r in rows]

    def update_flashcard_mastered(
        self, workspace_id: str, card_id: str, mastered: bool
    ) -> Optional[FlashcardRecord]:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE flashcards SET mastered = %s WHERE workspace_id = %s AND card_id = %s",
                (1 if mastered else 0, workspace_id, card_id),
            )
            if (cur.rowcount or 0) == 0:
                return None
            row = conn.execute(
                "SELECT * FROM flashcards WHERE workspace_id = %s AND card_id = %s",
                (workspace_id, card_id),
            ).fetchone()
        return self._row_to_flashcard(row) if row else None

    def review_flashcard(
        self, workspace_id: str, card_id: str, rating: str
    ) -> Optional[FlashcardRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM flashcards WHERE workspace_id = %s AND card_id = %s",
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
                SET mastered = %s, repetitions = %s, interval_days = %s, ease_factor = %s, next_review_at = %s
                WHERE workspace_id = %s AND card_id = %s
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
                "SELECT * FROM flashcards WHERE workspace_id = %s AND card_id = %s",
                (workspace_id, card_id),
            ).fetchone()
        return self._row_to_flashcard(updated) if updated else None

    def delete_flashcard(self, workspace_id: str, card_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM flashcards WHERE workspace_id = %s AND card_id = %s",
                (workspace_id, card_id),
            )
        return (cur.rowcount or 0) > 0
