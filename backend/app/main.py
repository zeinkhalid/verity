"""FastAPI entrypoint for VERITY backend."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, settings as default_settings
from app.demo_loader import (
    DemoPackSummary,
    LoadDemoPackResponse,
    list_demo_packs,
    load_demo_pack_into_workspace,
)
from app.ingestion.normalizer import IngestionError, ScannedPDFError, UnsupportedFileTypeError
from app.ingestion.service import IngestionService
from app.llm.adapter import OpenAICompatibleAdapter, StructuredLLMClient
from app.models import (
    AuditDraftRequest,
    AuditRunArtifact,
    CreateNoteRequest,
    CreateWorkspaceRequest,
    DocumentRecord,
    DocumentSummary,
    HybridSearchRequest,
    HybridSearchResponse,
    IngestResponse,
    IngestTextRequest,
    NoteRecord,
    QARequest,
    SpanChunk,
    StudyReviewerRequest,
    WorkspaceRecord,
)
from app.retrieval.dual import DualEvidenceRetriever
from app.retrieval.hybrid import HybridRetriever
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import Embedder, build_embedder
from app.verification.nli import NLIScorer, build_nli_scorer
from app.verification.pipeline import VerificationPipeline
from app.verification.verdict_engine import (
    BoundedAmbiguityEscalator,
    VerdictPolicyEngine,
)


def create_app(
    *,
    config: Settings | None = None,
    store: SQLiteStore | None = None,
    embedder: Embedder | None = None,
    nli_scorer: NLIScorer | None = None,
    llm_client: StructuredLLMClient | None = None,
) -> FastAPI:
    cfg = config or default_settings
    db = store or SQLiteStore(cfg.db_path)
    emb = embedder or build_embedder(
        backend=cfg.embedding_backend,
        model_name=cfg.embedding_model,
    )
    nli = nli_scorer or build_nli_scorer(
        backend=cfg.nli_backend,
        model_name=cfg.nli_model,
    )
    llm: StructuredLLMClient = llm_client or OpenAICompatibleAdapter(config=cfg)

    ingestion_service = IngestionService(store=db, embedder=emb, config=cfg)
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

    app = FastAPI(
        title="VERITY API",
        version="0.2.0",
        description="Evidence-first claim verification & contradiction auditing engine.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict[str, str | int]:
        return {
            "status": "ok",
            "embedding_model": emb.model_name,
            "embedding_dim": emb.dimension,
            "nli_model": nli.model_name,
            "llm_model": cfg.llm_model,
        }

    # === Workspaces ===

    @app.post("/api/workspaces", response_model=WorkspaceRecord, status_code=201)
    def create_workspace(payload: CreateWorkspaceRequest) -> WorkspaceRecord:
        ws = WorkspaceRecord(name=payload.name, description=payload.description)
        return db.create_workspace(ws)

    @app.get("/api/workspaces", response_model=list[WorkspaceRecord])
    def list_workspaces() -> list[WorkspaceRecord]:
        return db.list_workspaces()

    @app.get("/api/workspaces/{workspace_id}", response_model=WorkspaceRecord)
    def get_workspace(workspace_id: str) -> WorkspaceRecord:
        ws = db.get_workspace(workspace_id)
        if ws is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        return ws

    # === Documents & Zero-LLM Ingestion ===

    @app.post(
        "/api/workspaces/{workspace_id}/documents/text",
        response_model=IngestResponse,
        status_code=201,
    )
    def ingest_text_document(
        workspace_id: str,
        payload: IngestTextRequest,
    ) -> IngestResponse:
        if db.get_workspace(workspace_id) is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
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
    ) -> IngestResponse:
        if db.get_workspace(workspace_id) is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        if not file.filename:
            raise HTTPException(status_code=400, detail="Uploaded file must have a filename")

        content_bytes = await file.read()
        try:
            return ingestion_service.ingest_file(
                workspace_id=workspace_id,
                filename=file.filename,
                content_bytes=content_bytes,
                title=title,
            )
        except (UnsupportedFileTypeError, ScannedPDFError, IngestionError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get(
        "/api/workspaces/{workspace_id}/documents",
        response_model=list[DocumentSummary],
    )
    def list_documents(workspace_id: str) -> list[DocumentSummary]:
        if db.get_workspace(workspace_id) is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        return db.list_documents(workspace_id)

    @app.get("/api/documents/{doc_id}", response_model=DocumentRecord)
    def get_document(doc_id: str) -> DocumentRecord:
        doc = db.get_document(doc_id)
        if doc is None:
            raise HTTPException(status_code=404, detail="Document not found")
        return doc

    @app.get("/api/documents/{doc_id}/chunks", response_model=list[SpanChunk])
    def get_document_chunks(doc_id: str) -> list[SpanChunk]:
        if db.get_document(doc_id) is None:
            raise HTTPException(status_code=404, detail="Document not found")
        return db.get_document_chunks(doc_id)

    @app.delete("/api/workspaces/{workspace_id}/documents/{doc_id}", status_code=204)
    def delete_document(workspace_id: str, doc_id: str) -> None:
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
    ) -> HybridSearchResponse:
        if db.get_workspace(workspace_id) is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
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

    # === Phase 3: Verification Modes (Audit Any AI Draft + Corpus Q&A) ===

    @app.post(
        "/api/workspaces/{workspace_id}/audit-draft",
        response_model=AuditRunArtifact,
    )
    def audit_draft(
        workspace_id: str,
        payload: AuditDraftRequest,
    ) -> AuditRunArtifact:
        if db.get_workspace(workspace_id) is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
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
    ) -> AuditRunArtifact:
        if db.get_workspace(workspace_id) is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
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
    ) -> AuditRunArtifact:
        if db.get_workspace(workspace_id) is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        return pipeline.generate_study_reviewer(
            workspace_id=workspace_id,
            topic=payload.topic,
            max_claims=payload.max_claims,
            doc_ids=payload.doc_ids,
        )

    # === Second Brain Pinned Notes ===

    @app.get(
        "/api/workspaces/{workspace_id}/notes",
        response_model=list[NoteRecord],
    )
    def list_notes(workspace_id: str, limit: int = 50) -> list[NoteRecord]:
        if db.get_workspace(workspace_id) is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        return db.list_notes(workspace_id, limit=limit)

    @app.post(
        "/api/workspaces/{workspace_id}/notes",
        response_model=NoteRecord,
        status_code=201,
    )
    def create_note(
        workspace_id: str,
        payload: CreateNoteRequest,
    ) -> NoteRecord:
        if db.get_workspace(workspace_id) is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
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
    def delete_note(workspace_id: str, note_id: str) -> None:
        deleted = db.delete_note(workspace_id, note_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Note not found")

    @app.get(
        "/api/workspaces/{workspace_id}/runs",
        response_model=list[AuditRunArtifact],
    )
    def list_runs(workspace_id: str, limit: int = 25) -> list[AuditRunArtifact]:
        if db.get_workspace(workspace_id) is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        return db.list_audit_runs(workspace_id, limit=limit)

    @app.get("/api/runs/{run_id}", response_model=AuditRunArtifact)
    def get_run(run_id: str) -> AuditRunArtifact:
        run = db.get_audit_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Audit run not found")
        return run

    # === Phase 4: Preloaded Adversarial Demo Packs & Eval Scorecard ===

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

    @app.post("/api/demo-packs/{pack_id}/load", response_model=LoadDemoPackResponse, status_code=201)
    def load_demo_pack(pack_id: str) -> LoadDemoPackResponse:
        try:
            return load_demo_pack_into_workspace(
                pack_id=pack_id,
                store=db,
                ingestion_service=ingestion_service,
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
