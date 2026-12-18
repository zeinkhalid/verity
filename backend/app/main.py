"""FastAPI entrypoint for VERITY backend."""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
from pathlib import Path
from typing import Callable, Optional

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.auth import (
    AuthError,
    GoogleIdentity,
    create_access_token,
    hash_password,
    resolve_auth_secret,
    verify_access_token,
    verify_google_id_token,
    verify_password,
)
from app.config import Settings, settings as default_settings
from app.demo_loader import (
    DemoPackSummary,
    LoadDemoPackResponse,
    list_demo_packs,
    load_demo_pack_into_workspace,
)
from app.email_service import (
    LoginEmailSender,
    detect_email_provider,
    send_login_notification_email,
)
from app.ingestion.multimodal import MediaTranscriber
from app.ingestion.normalizer import IngestionError, ScannedPDFError, UnsupportedFileTypeError
from app.ingestion.service import IngestionService, UrlExtractor
from app.llm.adapter import OpenAICompatibleAdapter, StructuredLLMClient
from app.models import (
    AnalyzeWritingRequest,
    AuditDraftRequest,
    AuditRunArtifact,
    AuthProvidersResponse,
    AuthTokenResponse,
    ConceptExplainRequest,
    ConceptExplainResponse,
    CreateNoteRequest,
    CreateWorkspaceRequest,
    DocumentRecord,
    DocumentSummary,
    FeynmanGradeRequest,
    FeynmanGradeResponse,
    FlashcardRecord,
    GenerateFlashcardsRequest,
    GenerateQuizRequest,
    GoogleAuthRequest,
    HybridSearchRequest,
    HybridSearchResponse,
    IngestResponse,
    IngestTextRequest,
    IngestUrlRequest,
    LoginRequest,
    NoteRecord,
    PolishWritingRequest,
    QARequest,
    QuizSet,
    RegisterRequest,
    SpanChunk,
    StudyGuideRequest,
    StudyGuideResponse,
    StudyReviewerRequest,
    UpdateFlashcardRequest,
    UserPublic,
    UserRecord,
    WorkspaceRecord,
    WritingAnalysisResponse,
    WritingPolishResponse,
)
from app.retrieval.dual import DualEvidenceRetriever
from app.retrieval.hybrid import HybridRetriever
from app.storage.postgres_store import PostgresStore
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import Embedder, build_embedder
from app.study.concepts import explain_concept, generate_study_guide
from app.study.feynman import grade_feynman_explanation
from app.study.generator import StudyGenerator
from app.study.writing import analyze_writing, polish_writing
from app.verification.nli import NLIScorer, build_nli_scorer
from app.verification.pipeline import VerificationPipeline
from app.verification.verdict_engine import (
    BoundedAmbiguityEscalator,
    VerdictPolicyEngine,
)


def _to_public_user(user: UserRecord) -> UserPublic:
    return UserPublic(
        user_id=user.user_id,
        name=user.name,
        email=user.email,
        created_at=user.created_at,
    )


def create_app(
    *,
    config: Settings | None = None,
    store: SQLiteStore | None = None,
    embedder: Embedder | None = None,
    nli_scorer: NLIScorer | None = None,
    llm_client: StructuredLLMClient | None = None,
    auth_secret: str | None = None,
    google_verifier: Callable[[str, str], GoogleIdentity] | None = None,
    media_transcriber: MediaTranscriber | None = None,
    url_extractor: UrlExtractor | None = None,
    email_sender: LoginEmailSender | None = None,
) -> FastAPI:
    cfg = config or default_settings
    if store is not None:
        db = store
        storage_backend = getattr(store, "backend_name", "sqlite")
    else:
        db_url = (cfg.database_url or os.getenv("DATABASE_URL", "")).strip()
        if db_url.startswith(("postgres://", "postgresql://")):
            db = PostgresStore(db_url)  # type: ignore[assignment]
            storage_backend = "postgres"
        else:
            db = SQLiteStore(cfg.db_path)
            storage_backend = "sqlite"
    secret = auth_secret or resolve_auth_secret(cfg.data_dir)
    verify_google_fn = google_verifier or (
        lambda id_token, client_id: verify_google_id_token(
            id_token, expected_client_id=client_id
        )
    )
    send_email_fn: LoginEmailSender = email_sender or (
        lambda to_email, user_name, auth_method, is_new: send_login_notification_email(
            to_email=to_email,
            user_name=user_name,
            auth_method=auth_method,
            is_new_user=is_new,
            config=cfg,
        )
    )
    emb = embedder or build_embedder(
        backend=cfg.embedding_backend,
        model_name=cfg.embedding_model,
    )
    nli = nli_scorer or build_nli_scorer(
        backend=cfg.nli_backend,
        model_name=cfg.nli_model,
    )
    llm: StructuredLLMClient = llm_client or OpenAICompatibleAdapter(config=cfg)

    ingestion_service = IngestionService(
        store=db,
        embedder=emb,
        config=cfg,
        media_transcriber=media_transcriber,
        url_extractor=url_extractor,
    )
    retriever = HybridRetriever(store=db, embedder=emb, rrf_k=cfg.rrf_k)
    dual_retriever = DualEvidenceRetriever(hybrid_retriever=retriever)
    escalator = BoundedAmbiguityEscalator(llm=llm, model=cfg.escalation_model)
    verdict_engine = VerdictPolicyEngine(escalator=escalator)
    pipeline = VerificationPipeline(
        store=db,
        dual_retriever=dual_retriever,
        nli_scorer=nli,
        verdict_engine=verdict_engine,
        llm_client=llm,
        qa_model=cfg.llm_model,
        embedding_model_name=emb.model_name,
    )
    study_generator = StudyGenerator(
        store=db,
        retriever=retriever,
        llm_client=llm,
        model=cfg.llm_model,
    )

    app = FastAPI(
        title="VERITY API",
        version="0.3.0",
        description="Evidence-first claim verification & contradiction auditing engine.",
    )

    explicit_origins = [
        origin.strip()
        for origin in cfg.cors_origins.split(",")
        if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=explicit_origins or ["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_origin_regex=cfg.cors_origin_regex.strip() or None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # === Auth Dependency & Ownership Guard ===

    def get_current_user(
        authorization: Optional[str] = Header(default=None),
    ) -> UserRecord:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(
                status_code=401,
                detail="Authentication required. Please sign in.",
            )
        token = authorization.split(" ", 1)[1].strip()
        try:
            payload = verify_access_token(token, secret=secret)
        except AuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

        user = db.get_user_by_id(str(payload["sub"]))
        if user is None:
            raise HTTPException(status_code=401, detail="User account no longer exists.")
        return user

    def require_owned_workspace(workspace_id: str, user: UserRecord) -> WorkspaceRecord:
        ws = db.get_workspace(workspace_id, owner_id=user.user_id)
        if ws is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        return ws

    # === Public Health & Auth Routes ===

    @app.get("/health")
    def health() -> dict[str, str | int]:
        return {
            "status": "ok",
            "storage": storage_backend,
            "email_provider": detect_email_provider(cfg),
            "embedding_model": emb.model_name,
            "embedding_dim": emb.dimension,
            "nli_model": nli.model_name,
            "llm_model": cfg.llm_model,
        }

    @app.post("/api/auth/register", response_model=AuthTokenResponse, status_code=201)
    def register(
        payload: RegisterRequest,
        background_tasks: BackgroundTasks,
    ) -> AuthTokenResponse:
        email = payload.email.strip().lower()
        if "@" not in email or "." not in email.split("@")[-1]:
            raise HTTPException(status_code=422, detail="Please enter a valid email address.")
        if db.get_user_by_email(email) is not None:
            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists. Try signing in.",
            )

        try:
            pw_hash = hash_password(payload.password)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        user = UserRecord(
            name=payload.name.strip(),
            email=email,
            password_hash=pw_hash,
        )
        try:
            db.create_user(user)
        except Exception as exc:
            if isinstance(exc, sqlite3.IntegrityError) or "unique" in str(exc).lower() or "duplicate" in str(exc).lower():
                raise HTTPException(
                    status_code=409,
                    detail="An account with this email already exists.",
                ) from exc
            raise

        # Give every new user a clean starter notebook
        db.create_workspace(WorkspaceRecord(owner_id=user.user_id, name="My Notebook"))

        background_tasks.add_task(
            send_email_fn, user.email, user.name, "Email Sign-Up", True
        )

        token = create_access_token(user_id=user.user_id, email=user.email, secret=secret)
        return AuthTokenResponse(access_token=token, user=_to_public_user(user))

    @app.post("/api/auth/login", response_model=AuthTokenResponse)
    def login(payload: LoginRequest) -> AuthTokenResponse:
        email = payload.email.strip().lower()
        user = db.get_user_by_email(email)
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(status_code=401, detail="Invalid email or password.")

        token = create_access_token(user_id=user.user_id, email=user.email, secret=secret)
        return AuthTokenResponse(access_token=token, user=_to_public_user(user))

    @app.get("/api/auth/providers", response_model=AuthProvidersResponse)
    def auth_providers() -> AuthProvidersResponse:
        google_cid = cfg.google_client_id.strip()
        return AuthProvidersResponse(
            google_enabled=bool(google_cid),
            google_client_id=google_cid or None,
        )

    @app.post("/api/auth/google", response_model=AuthTokenResponse)
    def login_with_google(
        payload: GoogleAuthRequest,
        background_tasks: BackgroundTasks,
    ) -> AuthTokenResponse:
        client_id = cfg.google_client_id.strip()
        if not client_id:
            raise HTTPException(
                status_code=503,
                detail="Google Sign-In is not configured. Set VERITY_GOOGLE_CLIENT_ID in .env.",
            )
        try:
            identity = verify_google_fn(payload.id_token, client_id)
        except AuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

        user = db.get_user_by_email(identity.email)
        is_new_user = False
        if user is None:
            is_new_user = True
            user = UserRecord(
                name=identity.name,
                email=identity.email,
                password_hash=f"oauth-google${secrets.token_hex(24)}",
            )
            db.create_user(user)
            db.create_workspace(WorkspaceRecord(owner_id=user.user_id, name="My Notebook"))

        background_tasks.add_task(
            send_email_fn, user.email, user.name, "Google Sign-In", is_new_user
        )

        token = create_access_token(user_id=user.user_id, email=user.email, secret=secret)
        return AuthTokenResponse(access_token=token, user=_to_public_user(user))

    @app.get("/api/auth/me", response_model=UserPublic)
    def auth_me(current_user: UserRecord = Depends(get_current_user)) -> UserPublic:
        return _to_public_user(current_user)

    # === Workspaces (Protected & Per-User Isolated) ===

    @app.post("/api/workspaces", response_model=WorkspaceRecord, status_code=201)
    def create_workspace(
        payload: CreateWorkspaceRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> WorkspaceRecord:
        ws = WorkspaceRecord(
            owner_id=current_user.user_id,
            name=payload.name,
            description=payload.description,
        )
        return db.create_workspace(ws)

    @app.get("/api/workspaces", response_model=list[WorkspaceRecord])
    def list_workspaces(
        current_user: UserRecord = Depends(get_current_user),
    ) -> list[WorkspaceRecord]:
        return db.list_workspaces(owner_id=current_user.user_id)

    @app.get("/api/workspaces/{workspace_id}", response_model=WorkspaceRecord)
    def get_workspace(
        workspace_id: str,
        current_user: UserRecord = Depends(get_current_user),
    ) -> WorkspaceRecord:
        return require_owned_workspace(workspace_id, current_user)

    @app.delete("/api/workspaces/{workspace_id}", status_code=204)
    def delete_workspace(
        workspace_id: str,
        current_user: UserRecord = Depends(get_current_user),
    ) -> None:
        deleted = db.delete_workspace(workspace_id, owner_id=current_user.user_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Workspace not found")

    # === Documents & Zero-LLM Ingestion ===

    @app.post(
        "/api/workspaces/{workspace_id}/documents/text",
        response_model=IngestResponse,
        status_code=201,
    )
    def ingest_text_document(
        workspace_id: str,
        payload: IngestTextRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> IngestResponse:
        require_owned_workspace(workspace_id, current_user)
        try:
            return ingestion_service.ingest_text(
                workspace_id=workspace_id,
                title=payload.title,
                content=payload.content,
                source_type=payload.source_type,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post(
        "/api/workspaces/{workspace_id}/documents/upload",
        response_model=IngestResponse,
        status_code=201,
    )
    async def upload_document(
        workspace_id: str,
        file: UploadFile = File(...),
        title: str | None = Form(default=None),
        current_user: UserRecord = Depends(get_current_user),
    ) -> IngestResponse:
        require_owned_workspace(workspace_id, current_user)
        if not file.filename:
            raise HTTPException(status_code=400, detail="Uploaded file must have a filename")

        content_bytes = await file.read()
        try:
            return await run_in_threadpool(
                ingestion_service.ingest_file,
                workspace_id=workspace_id,
                filename=file.filename,
                content_bytes=content_bytes,
                title=title,
            )
        except (UnsupportedFileTypeError, ScannedPDFError, IngestionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post(
        "/api/workspaces/{workspace_id}/documents/url",
        response_model=IngestResponse,
        status_code=201,
    )
    async def ingest_url_document(
        workspace_id: str,
        payload: IngestUrlRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> IngestResponse:
        require_owned_workspace(workspace_id, current_user)
        try:
            return await run_in_threadpool(
                ingestion_service.ingest_url,
                workspace_id=workspace_id,
                url=payload.url,
                title=payload.title,
            )
        except (IngestionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get(
        "/api/workspaces/{workspace_id}/documents",
        response_model=list[DocumentSummary],
    )
    def list_documents(
        workspace_id: str,
        current_user: UserRecord = Depends(get_current_user),
    ) -> list[DocumentSummary]:
        require_owned_workspace(workspace_id, current_user)
        return db.list_documents(workspace_id)

    @app.get("/api/documents/{doc_id}", response_model=DocumentRecord)
    def get_document(
        doc_id: str,
        current_user: UserRecord = Depends(get_current_user),
    ) -> DocumentRecord:
        doc = db.get_document(doc_id)
        if doc is None:
            raise HTTPException(status_code=404, detail="Document not found")
        require_owned_workspace(doc.workspace_id, current_user)
        return doc

    @app.get("/api/documents/{doc_id}/chunks", response_model=list[SpanChunk])
    def get_document_chunks(
        doc_id: str,
        current_user: UserRecord = Depends(get_current_user),
    ) -> list[SpanChunk]:
        doc = db.get_document(doc_id)
        if doc is None:
            raise HTTPException(status_code=404, detail="Document not found")
        require_owned_workspace(doc.workspace_id, current_user)
        return db.get_document_chunks(doc_id)

    @app.delete("/api/workspaces/{workspace_id}/documents/{doc_id}", status_code=204)
    def delete_document(
        workspace_id: str,
        doc_id: str,
        current_user: UserRecord = Depends(get_current_user),
    ) -> None:
        require_owned_workspace(workspace_id, current_user)
        deleted = db.delete_document(workspace_id, doc_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Document not found")

    # === Hybrid Retrieval ===

    @app.post(
        "/api/workspaces/{workspace_id}/search",
        response_model=HybridSearchResponse,
    )
    def hybrid_search(
        workspace_id: str,
        payload: HybridSearchRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> HybridSearchResponse:
        require_owned_workspace(workspace_id, current_user)
        results = retriever.search(
            workspace_id=workspace_id,
            query=payload.query,
            top_k=payload.top_k,
            max_per_doc=payload.max_per_doc,
            doc_ids=payload.doc_ids,
        )
        return HybridSearchResponse(
            workspace_id=workspace_id,
            query=payload.query,
            results=results,
        )

    # === Verification Modes (Audit Draft + Corpus Q&A + Study Reviewer) ===

    @app.post(
        "/api/workspaces/{workspace_id}/audit-draft",
        response_model=AuditRunArtifact,
    )
    def audit_draft(
        workspace_id: str,
        payload: AuditDraftRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> AuditRunArtifact:
        require_owned_workspace(workspace_id, current_user)
        return pipeline.audit_draft(
            workspace_id=workspace_id,
            draft_text=payload.draft_text,
            max_claims=payload.max_claims,
            doc_ids=payload.doc_ids,
        )

    @app.post(
        "/api/workspaces/{workspace_id}/qa",
        response_model=AuditRunArtifact,
    )
    def corpus_qa(
        workspace_id: str,
        payload: QARequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> AuditRunArtifact:
        require_owned_workspace(workspace_id, current_user)
        return pipeline.answer_question(
            workspace_id=workspace_id,
            question=payload.question,
            max_claims=payload.max_claims,
            doc_ids=payload.doc_ids,
        )

    @app.post(
        "/api/workspaces/{workspace_id}/reviewer",
        response_model=AuditRunArtifact,
    )
    def generate_study_reviewer(
        workspace_id: str,
        payload: StudyReviewerRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> AuditRunArtifact:
        require_owned_workspace(workspace_id, current_user)
        return pipeline.generate_study_reviewer(
            workspace_id=workspace_id,
            topic=payload.topic,
            max_claims=payload.max_claims,
            doc_ids=payload.doc_ids,
        )

    # === Student Study Studio: Practice Quizzes & Active-Recall Flashcards ===

    @app.post(
        "/api/workspaces/{workspace_id}/quiz",
        response_model=QuizSet,
    )
    def generate_quiz(
        workspace_id: str,
        payload: GenerateQuizRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> QuizSet:
        require_owned_workspace(workspace_id, current_user)
        return study_generator.generate_quiz(
            workspace_id=workspace_id,
            topic=payload.topic,
            num_questions=payload.num_questions,
        )

    @app.get(
        "/api/workspaces/{workspace_id}/quizzes",
        response_model=list[QuizSet],
    )
    def list_quizzes(
        workspace_id: str,
        limit: int = 10,
        current_user: UserRecord = Depends(get_current_user),
    ) -> list[QuizSet]:
        require_owned_workspace(workspace_id, current_user)
        return db.list_quizzes(workspace_id, limit=limit)

    @app.post(
        "/api/workspaces/{workspace_id}/flashcards/generate",
        response_model=list[FlashcardRecord],
    )
    async def generate_flashcards(
        workspace_id: str,
        payload: GenerateFlashcardsRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> list[FlashcardRecord]:
        require_owned_workspace(workspace_id, current_user)
        return await run_in_threadpool(
            study_generator.generate_flashcards,
            workspace_id=workspace_id,
            topic=payload.topic,
            num_cards=payload.num_cards,
            coverage=payload.coverage,
        )

    @app.get(
        "/api/workspaces/{workspace_id}/flashcards",
        response_model=list[FlashcardRecord],
    )
    def list_flashcards(
        workspace_id: str,
        limit: int = 300,
        current_user: UserRecord = Depends(get_current_user),
    ) -> list[FlashcardRecord]:
        require_owned_workspace(workspace_id, current_user)
        return db.list_flashcards(workspace_id, limit=limit)

    @app.post(
        "/api/workspaces/{workspace_id}/study-guide",
        response_model=StudyGuideResponse,
    )
    async def generate_study_guide_route(
        workspace_id: str,
        payload: StudyGuideRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> StudyGuideResponse:
        require_owned_workspace(workspace_id, current_user)
        return await run_in_threadpool(
            generate_study_guide,
            store=db,
            retriever=retriever,
            workspace_id=workspace_id,
            topic=payload.topic,
            max_lessons=payload.max_lessons,
            llm_client=llm,
            model=cfg.llm_model,
        )

    @app.post(
        "/api/workspaces/{workspace_id}/explain",
        response_model=ConceptExplainResponse,
    )
    async def explain_concept_route(
        workspace_id: str,
        payload: ConceptExplainRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> ConceptExplainResponse:
        require_owned_workspace(workspace_id, current_user)
        return await run_in_threadpool(
            explain_concept,
            store=db,
            retriever=retriever,
            workspace_id=workspace_id,
            concept=payload.concept,
            llm_client=llm,
            model=cfg.llm_model,
        )

    @app.patch(
        "/api/workspaces/{workspace_id}/flashcards/{card_id}",
        response_model=FlashcardRecord,
    )
    def update_flashcard(
        workspace_id: str,
        card_id: str,
        payload: UpdateFlashcardRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> FlashcardRecord:
        require_owned_workspace(workspace_id, current_user)
        if payload.rating is not None:
            updated = db.review_flashcard(workspace_id, card_id, payload.rating)
        elif payload.mastered is not None:
            updated = db.update_flashcard_mastered(workspace_id, card_id, payload.mastered)
        else:
            raise HTTPException(
                status_code=422,
                detail="Provide either 'rating' (again|hard|good|easy) or 'mastered' (bool).",
            )
        if updated is None:
            raise HTTPException(status_code=404, detail="Flashcard not found")
        return updated

    @app.post(
        "/api/workspaces/{workspace_id}/feynman",
        response_model=FeynmanGradeResponse,
    )
    async def grade_feynman_route(
        workspace_id: str,
        payload: FeynmanGradeRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> FeynmanGradeResponse:
        require_owned_workspace(workspace_id, current_user)
        return await run_in_threadpool(
            grade_feynman_explanation,
            store=db,
            retriever=retriever,
            workspace_id=workspace_id,
            topic=payload.topic,
            student_explanation=payload.student_explanation,
            llm_client=llm,
            model=cfg.llm_model,
        )

    @app.delete(
        "/api/workspaces/{workspace_id}/flashcards/{card_id}",
        status_code=204,
    )
    def delete_flashcard(
        workspace_id: str,
        card_id: str,
        current_user: UserRecord = Depends(get_current_user),
    ) -> None:
        require_owned_workspace(workspace_id, current_user)
        deleted = db.delete_flashcard(workspace_id, card_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Flashcard not found")

    # === Writing Studio: AI-Style Pattern Analyzer & Natural Voice Polisher ===

    @app.post("/api/writing/analyze", response_model=WritingAnalysisResponse)
    def analyze_writing_route(
        payload: AnalyzeWritingRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> WritingAnalysisResponse:
        _ = current_user
        return analyze_writing(payload.text)

    @app.post("/api/writing/polish", response_model=WritingPolishResponse)
    def polish_writing_route(
        payload: PolishWritingRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> WritingPolishResponse:
        _ = current_user
        return polish_writing(
            text=payload.text,
            tone=payload.tone,
            llm_client=llm,
            model=cfg.llm_model,
        )

    # === Second Brain Pinned Notes ===

    @app.get(
        "/api/workspaces/{workspace_id}/notes",
        response_model=list[NoteRecord],
    )
    def list_notes(
        workspace_id: str,
        limit: int = 50,
        current_user: UserRecord = Depends(get_current_user),
    ) -> list[NoteRecord]:
        require_owned_workspace(workspace_id, current_user)
        return db.list_notes(workspace_id, limit=limit)

    @app.post(
        "/api/workspaces/{workspace_id}/notes",
        response_model=NoteRecord,
        status_code=201,
    )
    def create_note(
        workspace_id: str,
        payload: CreateNoteRequest,
        current_user: UserRecord = Depends(get_current_user),
    ) -> NoteRecord:
        require_owned_workspace(workspace_id, current_user)
        note = NoteRecord(
            workspace_id=workspace_id,
            title=payload.title,
            content=payload.content,
            claim_id=payload.claim_id,
            doc_id=payload.doc_id,
            quote=payload.quote,
        )
        return db.create_note(note)

    @app.delete("/api/workspaces/{workspace_id}/notes/{note_id}", status_code=204)
    def delete_note(
        workspace_id: str,
        note_id: str,
        current_user: UserRecord = Depends(get_current_user),
    ) -> None:
        require_owned_workspace(workspace_id, current_user)
        deleted = db.delete_note(workspace_id, note_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Note not found")

    @app.get(
        "/api/workspaces/{workspace_id}/runs",
        response_model=list[AuditRunArtifact],
    )
    def list_runs(
        workspace_id: str,
        limit: int = 25,
        current_user: UserRecord = Depends(get_current_user),
    ) -> list[AuditRunArtifact]:
        require_owned_workspace(workspace_id, current_user)
        return db.list_audit_runs(workspace_id, limit=limit)

    @app.get("/api/runs/{run_id}", response_model=AuditRunArtifact)
    def get_run(
        run_id: str,
        current_user: UserRecord = Depends(get_current_user),
    ) -> AuditRunArtifact:
        run = db.get_audit_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Audit run not found")
        require_owned_workspace(run.workspace_id, current_user)
        return run

    # === Optional Demo Packs & Public Eval Scorecard ===

    @app.get("/api/demo-packs", response_model=list[DemoPackSummary])
    def get_demo_packs() -> list[DemoPackSummary]:
        return [
            DemoPackSummary(
                pack_id=m.pack_id,
                name=m.name,
                domain=m.domain,
                description=m.description,
                document_count=len(m.documents),
                sample_qa_question=m.sample_qa_question,
                sample_flawed_ai_draft=m.sample_flawed_ai_draft,
            )
            for m in list_demo_packs()
        ]

    @app.post(
        "/api/demo-packs/{pack_id}/load",
        response_model=LoadDemoPackResponse,
        status_code=201,
    )
    def load_demo_pack(
        pack_id: str,
        current_user: UserRecord = Depends(get_current_user),
    ) -> LoadDemoPackResponse:
        try:
            return load_demo_pack_into_workspace(
                pack_id=pack_id,
                store=db,
                ingestion_service=ingestion_service,
                owner_id=current_user.user_id,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/eval/report")
    def get_eval_report() -> dict[str, object]:
        report_path = Path(__file__).resolve().parents[2] / "eval" / "results" / "latest_report.json"
        if not report_path.exists():
            raise HTTPException(
                status_code=404,
                detail="No evaluation report found yet. Run `python eval/run_ablation.py` first.",
            )
        return json.loads(report_path.read_text(encoding="utf-8"))

    return app


app = create_app()
