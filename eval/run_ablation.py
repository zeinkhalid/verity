"""Reproducible CLI Ablation Benchmark & Replay Exporter for VERITY.

Usage:
    python eval/run_ablation.py
    python eval/run_ablation.py --nli-backend heuristic --embedding-backend hash
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

# Allow running directly from repo root without manual PYTHONPATH
REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings
from app.demo_loader import list_demo_packs, load_demo_pack_into_workspace
from app.ingestion.service import IngestionService
from app.models import AtomicClaim, VerdictLabel
from app.retrieval.dual import DualEvidenceRetriever
from app.retrieval.hybrid import HybridRetriever
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import build_embedder
from app.verification.nli import build_nli_scorer
from app.verification.pipeline import VerificationPipeline
from app.verification.verdict_engine import VerdictPolicyEngine, VerdictThresholds

ALL_LABELS = [
    VerdictLabel.SUPPORTED.value,
    VerdictLabel.SCOPE_DRIFT.value,
    VerdictLabel.DISPUTED.value,
    VerdictLabel.CONTRADICTED.value,
    VerdictLabel.UNSUPPORTED.value,
]


def _compute_metrics(records: list[dict[str, object]]) -> dict[str, object]:
    total = len(records)
    correct = sum(1 for r in records if r["predicted"] == r["expected"])

    per_class: dict[str, dict[str, float | int]] = {}
    f1s: list[float] = []
    for label in ALL_LABELS:
        tp = sum(1 for r in records if r["expected"] == label and r["predicted"] == label)
        fp = sum(1 for r in records if r["expected"] != label and r["predicted"] == label)
        fn = sum(1 for r in records if r["expected"] == label and r["predicted"] != label)
        support = sum(1 for r in records if r["expected"] == label)
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        f1s.append(f1)
        per_class[label] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": support,
        }

    # Conflict recall: ground-truth CONTRADICTED or DISPUTED flagged as either conflict state
    conflict_gt = [r for r in records if r["expected"] in {"CONTRADICTED", "DISPUTED"}]
    conflict_caught = sum(
        1 for r in conflict_gt if r["predicted"] in {"CONTRADICTED", "DISPUTED"}
    )
    conflict_recall = conflict_caught / len(conflict_gt) if conflict_gt else 0.0

    # Scope drift catch rate
    scope_gt = [r for r in records if r["expected"] == "SCOPE_DRIFT"]
    scope_caught = sum(1 for r in scope_gt if r["predicted"] == "SCOPE_DRIFT")
    scope_recall = scope_caught / len(scope_gt) if scope_gt else 0.0

    # Hallucination leak rate: CONTRADICTED or UNSUPPORTED falsely marked SUPPORTED
    bad_gt = [r for r in records if r["expected"] in {"CONTRADICTED", "UNSUPPORTED"}]
    leaked = sum(1 for r in bad_gt if r["predicted"] == "SUPPORTED")
    leak_rate = leaked / len(bad_gt) if bad_gt else 0.0

    latencies = [float(r["latency_ms"]) for r in records]
    latencies_sorted = sorted(latencies)
    p50 = statistics.median(latencies_sorted) if latencies_sorted else 0.0
    p95_idx = min(len(latencies_sorted) - 1, int(len(latencies_sorted) * 0.95))
    p95 = latencies_sorted[p95_idx] if latencies_sorted else 0.0

    total_spans = sum(int(r["spans_checked"]) for r in records)
    valid_spans = sum(int(r["spans_valid"]) for r in records)
    offset_rate = (valid_spans / total_spans) if total_spans > 0 else 1.0

    failures = [
        {
            "id": r["id"],
            "pack_id": r["pack_id"],
            "category": r["category"],
            "claim": r["claim"],
            "expected": r["expected"],
            "predicted": r["predicted"],
            "explanation": r["explanation"],
        }
        for r in records
        if r["predicted"] != r["expected"]
    ]

    return {
        "total_cases": total,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "macro_f1": round(sum(f1s) / len(f1s), 4),
        "conflict_recall": round(conflict_recall, 4),
        "scope_drift_recall": round(scope_recall, 4),
        "hallucination_leak_rate": round(leak_rate, 4),
        "offset_provenance_rate": round(offset_rate, 4),
        "latency_p50_ms": round(p50, 2),
        "latency_p95_ms": round(p95, 2),
        "per_class": per_class,
        "failure_count": len(failures),
        "failure_cases": failures[:15],
    }


def run_ablation(
    *,
    dataset_path: Path,
    packs_dir: Path,
    output_report_path: Path,
    replays_dir: Path,
    embedding_backend: str = "hash",
    nli_backend: str = "heuristic",
) -> dict[str, object]:
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    cases = dataset["cases"]

    with tempfile.TemporaryDirectory(prefix="verity_eval_") as tmp:
        db_path = Path(tmp) / "eval.db"
        cfg = Settings(
            db_path=db_path,
            embedding_backend=embedding_backend,
            nli_backend=nli_backend,
            chunk_target_chars=450,
            chunk_max_chars=750,
            chunk_overlap_sentences=1,
        )
        store = SQLiteStore(db_path)
        embedder = build_embedder(backend=embedding_backend, model_name=cfg.embedding_model)
        nli_scorer = build_nli_scorer(backend=nli_backend, model_name=cfg.nli_model)
        ingest = IngestionService(store=store, embedder=embedder, config=cfg)
        hybrid = HybridRetriever(store=store, embedder=embedder, rrf_k=cfg.rrf_k)
        dual = DualEvidenceRetriever(hybrid_retriever=hybrid)

        # Ingest all demo packs once
        pack_workspaces: dict[str, str] = {}
        loaded_packs = {}
        for manifest in list_demo_packs(packs_dir=packs_dir):
            loaded = load_demo_pack_into_workspace(
                pack_id=manifest.pack_id,
                store=store,
                ingestion_service=ingest,
                packs_dir=packs_dir,
            )
            pack_workspaces[manifest.pack_id] = loaded.workspace.workspace_id
            loaded_packs[manifest.pack_id] = loaded

        variants = [
            {
                "id": "naive_rag",
                "name": "Naive RAG Baseline",
                "description": "Single-channel retrieval, no deterministic gates, permissive support threshold (0.50).",
                "enable_counter": False,
                "enable_det": False,
                "thresholds": VerdictThresholds(entail_threshold=0.50, contra_threshold=0.75),
            },
            {
                "id": "nli_only",
                "name": "NLI-Only (No Counter-Retrieval / No Det Gates)",
                "description": "Calibrated NLI thresholds over standard retrieval without counter-evidence or deterministic checks.",
                "enable_counter": False,
                "enable_det": False,
                "thresholds": VerdictThresholds(entail_threshold=0.65, contra_threshold=0.60),
            },
            {
                "id": "verity_full",
                "name": "VERITY (Dual Counter-Retrieval + Deterministic Gates + NLI)",
                "description": "Full local evidence-enforced pipeline with cross-doc counter-retrieval, offset/numeric/negation/scope gates, and 5-state verdicts.",
                "enable_counter": True,
                "enable_det": True,
                "thresholds": VerdictThresholds(entail_threshold=0.65, contra_threshold=0.60),
            },
        ]

        variant_results: list[dict[str, object]] = []
        full_verity_pipeline: VerificationPipeline | None = None

        for variant in variants:
            engine = VerdictPolicyEngine(
                thresholds=variant["thresholds"],
                escalator=None,
                enable_deterministic_gates=variant["enable_det"],
                enable_escalation=False,
            )
            pipeline = VerificationPipeline(
                store=store,
                dual_retriever=dual,
                nli_scorer=nli_scorer,
                verdict_engine=engine,
                llm_client=None,
                embedding_model_name=embedder.model_name,
            )
            if variant["id"] == "verity_full":
                full_verity_pipeline = pipeline

            records: list[dict[str, object]] = []
            for case in cases:
                ws_id = pack_workspaces[case["pack_id"]]
                claim = AtomicClaim(original_sentence_idx=0, text=case["claim"])
                t0 = time.perf_counter()
                verdicts = pipeline._verify_claims(
                    workspace_id=ws_id,
                    claims=[claim],
                    enable_counter_retrieval=variant["enable_counter"],
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                v = verdicts[0]

                # Verify exact offset provenance on every cited span
                spans = [*v.supporting_spans, *v.contradicting_spans]
                valid_count = 0
                for link in spans:
                    doc = store.get_document(link.doc_id)
                    if doc and doc.canonical_text[link.start_char : link.end_char] == link.verbatim_quote:
                        valid_count += 1

                records.append(
                    {
                        "id": case["id"],
                        "pack_id": case["pack_id"],
                        "category": case["category"],
                        "claim": case["claim"],
                        "expected": case["expected_verdict"],
                        "predicted": v.verdict.value,
                        "explanation": v.explanation,
                        "latency_ms": elapsed_ms,
                        "spans_checked": len(spans),
                        "spans_valid": valid_count,
                    }
                )

            metrics = _compute_metrics(records)
            variant_results.append(
                {
                    "variant_id": variant["id"],
                    "name": variant["name"],
                    "description": variant["description"],
                    "metrics": metrics,
                }
            )

        # Export full-fidelity replay bundles for each demo pack using Full VERITY
        assert full_verity_pipeline is not None
        replays_dir.mkdir(parents=True, exist_ok=True)
        exported_replays: list[str] = []

        for pack_id, loaded in loaded_packs.items():
            ws_id = loaded.workspace.workspace_id
            audit_run = full_verity_pipeline.audit_draft(
                workspace_id=ws_id,
                draft_text=loaded.sample_flawed_ai_draft,
                persist=False,
            )
            qa_run = full_verity_pipeline.answer_question(
                workspace_id=ws_id,
                question=loaded.sample_qa_question,
                persist=False,
            )
            reviewer_run = full_verity_pipeline.generate_study_reviewer(
                workspace_id=ws_id,
                topic=None,
                persist=False,
            )
            docs_full = [
                store.get_document(d.doc_id).model_dump(mode="json")  # type: ignore[union-attr]
                for d in loaded.documents
            ]
            replay_bundle = {
                "pack_id": pack_id,
                "workspace": loaded.workspace.model_dump(mode="json"),
                "documents": docs_full,
                "sample_qa_question": loaded.sample_qa_question,
                "sample_flawed_ai_draft": loaded.sample_flawed_ai_draft,
                "draft_audit_run": audit_run.model_dump(mode="json"),
                "qa_run": qa_run.model_dump(mode="json"),
                "reviewer_run": reviewer_run.model_dump(mode="json"),
            }
            out_file = replays_dir / f"{pack_id}.json"
            out_file.write_text(json.dumps(replay_bundle, indent=2), encoding="utf-8")
            exported_replays.append(str(out_file.relative_to(REPO_ROOT)))

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_name": dataset["dataset_name"],
        "dataset_version": dataset["version"],
        "total_cases": len(cases),
        "embedding_model": embedder.model_name,
        "nli_model": nli_scorer.model_name,
        "variants": variant_results,
        "exported_replays": exported_replays,
    }

    output_report_path.parent.mkdir(parents=True, exist_ok=True)
    output_report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run VERITY CLI ablation benchmark.")
    parser.add_argument("--embedding-backend", default="auto", choices=["auto", "fastembed", "hash"])
    parser.add_argument("--nli-backend", default="auto", choices=["auto", "onnx", "transformers", "heuristic"])
    args = parser.parse_args()

    report = run_ablation(
        dataset_path=REPO_ROOT / "eval" / "datasets" / "adversarial_benchmark.json",
        packs_dir=REPO_ROOT / "demo_packs",
        output_report_path=REPO_ROOT / "eval" / "results" / "latest_report.json",
        replays_dir=REPO_ROOT / "eval" / "results" / "replays",
        embedding_backend=args.embedding_backend,
        nli_backend=args.nli_backend,
    )

    print(f"\n=== {report['dataset_name']} ({report['total_cases']} claims) ===")
    print(f"Embedder: {report['embedding_model']} | NLI: {report['nli_model']}\n")
    header = f"{'Variant':<56} | {'Acc':>6} | {'MacF1':>6} | {'ConfR':>6} | {'ScopeR':>6} | {'Leak':>6} | {'Offset':>6}"
    print(header)
    print("-" * len(header))
    for v in report["variants"]:
        m = v["metrics"]
        print(
            f"{v['name']:<56} | "
            f"{m['accuracy']:>6.1%} | "
            f"{m['macro_f1']:>6.1%} | "
            f"{m['conflict_recall']:>6.1%} | "
            f"{m['scope_drift_recall']:>6.1%} | "
            f"{m['hallucination_leak_rate']:>6.1%} | "
            f"{m['offset_provenance_rate']:>6.1%}"
        )
    print(f"\nReport saved to eval/results/latest_report.json")
    print(f"Exported {len(report['exported_replays'])} replay bundles to eval/results/replays/\n")


if __name__ == "__main__":
    main()
