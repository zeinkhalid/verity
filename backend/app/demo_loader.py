"""Loader for preloaded adversarial demo packs."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

from app.ingestion.service import IngestionService
from app.models import DocumentSummary, SourceType, WorkspaceRecord
from app.storage.sqlite_store import SQLiteStore


class DemoPackDocument(BaseModel):
    title: str
    source_type: SourceType = SourceType.MD
    content: str


class DemoPackManifest(BaseModel):
    pack_id: str
    name: str
    domain: str
    description: str
    sample_qa_question: str
    sample_flawed_ai_draft: str
    documents: list[DemoPackDocument] = Field(default_factory=list)


class DemoPackSummary(BaseModel):
    pack_id: str
    name: str
    domain: str
    description: str
    document_count: int
    sample_qa_question: str
    sample_flawed_ai_draft: str


class LoadDemoPackResponse(BaseModel):
    pack_id: str
    workspace: WorkspaceRecord
    documents: list[DocumentSummary]
    sample_qa_question: str
    sample_flawed_ai_draft: str


def default_demo_packs_dir() -> Path:
    # backend/app/demo_loader.py -> repo_root/demo_packs
    return Path(__file__).resolve().parents[2] / "demo_packs"


def list_demo_packs(packs_dir: Path | None = None) -> list[DemoPackManifest]:
    root = packs_dir or default_demo_packs_dir()
    if not root.exists():
        return []
    manifests: list[DemoPackManifest] = []
    for pack_file in sorted(root.glob("*/pack.json")):
        manifests.append(DemoPackManifest.model_validate_json(pack_file.read_text(encoding="utf-8")))
    return manifests


def get_demo_pack(pack_id: str, packs_dir: Path | None = None) -> DemoPackManifest | None:
    root = packs_dir or default_demo_packs_dir()
    pack_file = root / pack_id / "pack.json"
    if not pack_file.exists():
        return None
    return DemoPackManifest.model_validate_json(pack_file.read_text(encoding="utf-8"))


def load_demo_pack_into_workspace(
    *,
    pack_id: str,
    store: SQLiteStore,
    ingestion_service: IngestionService,
    owner_id: str | None = None,
    packs_dir: Path | None = None,
) -> LoadDemoPackResponse:
    manifest = get_demo_pack(pack_id, packs_dir=packs_dir)
    if manifest is None:
        raise FileNotFoundError(f"Demo pack '{pack_id}' not found.")

    ws = store.create_workspace(
        WorkspaceRecord(
            owner_id=owner_id,
            name=manifest.name,
            description=manifest.description,
        )
    )
    docs: list[DocumentSummary] = []
    for doc in manifest.documents:
        res = ingestion_service.ingest_text(
            workspace_id=ws.workspace_id,
            title=doc.title,
            content=doc.content,
            source_type=doc.source_type,
        )
        docs.append(res.document)

    return LoadDemoPackResponse(
        pack_id=manifest.pack_id,
        workspace=ws,
        documents=docs,
        sample_qa_question=manifest.sample_qa_question,
        sample_flawed_ai_draft=manifest.sample_flawed_ai_draft,
    )
