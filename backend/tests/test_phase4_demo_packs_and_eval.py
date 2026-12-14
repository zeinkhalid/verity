"""Phase 4 tests: demo pack API loading, eval report endpoint, and ablation invariants."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import HashEmbedder
from app.verification.nli import LexicalHeuristicNLIScorer

REPO_ROOT = Path(__file__).resolve().parents[2]


def _build_client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "phase4_test.db"
    cfg = Settings(db_path=db_path, embedding_backend="hash", nli_backend="heuristic")
    store = SQLiteStore(db_path)
    app = create_app(
        config=cfg,
        store=store,
        embedder=HashEmbedder(dimension=384),
        nli_scorer=LexicalHeuristicNLIScorer(),
        llm_client=None,
        auth_secret="test-secret",
    )
    client = TestClient(app)
    reg = client.post(
        "/api/auth/register",
        json={"name": "Test User", "email": "phase4@verity.test", "password": "password123"},
    )
    assert reg.status_code == 201
    client.headers["Authorization"] = f"Bearer {reg.json()['access_token']}"
    return client


def test_demo_packs_list_load_and_audit_flow(tmp_path: Path) -> None:
    client = _build_client(tmp_path)

    packs_resp = client.get("/api/demo-packs")
    assert packs_resp.status_code == 200
    packs = packs_resp.json()
    pack_ids = {p["pack_id"] for p in packs}
    assert pack_ids == {
        "sleep_memory_study",
        "policy_revisions",
        "disputed_research",
        "conflicting_rfcs",
    }

    # Load one pack in 1 click and audit its preloaded flawed AI draft
    load_resp = client.post("/api/demo-packs/policy_revisions/load")
    assert load_resp.status_code == 201
    loaded = load_resp.json()
    ws_id = loaded["workspace"]["workspace_id"]
    assert len(loaded["documents"]) == 4

    audit_resp = client.post(
        f"/api/workspaces/{ws_id}/audit-draft",
        json={"draft_text": loaded["sample_flawed_ai_draft"]},
    )
    assert audit_resp.status_code == 200
    artifact = audit_resp.json()
    assert artifact["summary_metrics"]["total_claims"] >= 4
    verdicts = {c["verdict"] for c in artifact["claims"]}
    # Should surface real issues rather than rubber-stamping everything as SUPPORTED
    assert verdicts != {"SUPPORTED"}


def test_eval_report_endpoint_and_ablation_release_gates(tmp_path: Path) -> None:
    client = _build_client(tmp_path)

    report_resp = client.get("/api/eval/report")
    assert report_resp.status_code == 200
    report = report_resp.json()
    assert report["total_cases"] == 45

    by_id = {v["variant_id"]: v["metrics"] for v in report["variants"]}
    naive = by_id["naive_rag"]
    verity = by_id["verity_full"]

    # Release gates: VERITY outperforms Naive RAG, 100% offset integrity, <10% hallucination leak
    assert verity["macro_f1"] > naive["macro_f1"]
    assert verity["scope_drift_recall"] > naive["scope_drift_recall"]
    assert verity["offset_provenance_rate"] == 1.0
    assert verity["hallucination_leak_rate"] <= 0.10
    assert verity["conflict_recall"] >= 0.80


def test_exported_replay_bundles_satisfy_exact_offset_provenance() -> None:
    replays_dir = REPO_ROOT / "eval" / "results" / "replays"
    for pack_id in ("policy_revisions", "disputed_research", "conflicting_rfcs"):
        bundle_path = replays_dir / f"{pack_id}.json"
        assert bundle_path.exists()
        bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
        docs_by_id = {d["doc_id"]: d["canonical_text"] for d in bundle["documents"]}

        for run_key in ("draft_audit_run", "qa_run"):
            run = bundle[run_key]
            for claim_v in run["claims"]:
                for link in [*claim_v["supporting_spans"], *claim_v["contradicting_spans"]]:
                    canonical = docs_by_id[link["doc_id"]]
                    assert (
                        canonical[link["start_char"] : link["end_char"]]
                        == link["verbatim_quote"]
                    )
