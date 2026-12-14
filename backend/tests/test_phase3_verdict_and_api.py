"""Phase 3 tests: 5-state verdicts, hard invariants (Non-Override, Offset, Disputed, Abstention), and Q&A / Draft Audit APIs."""

from __future__ import annotations

from pathlib import Path
from typing import TypeVar

from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.config import Settings
from app.main import create_app
from app.models import (
    AtomicClaim,
    ClaimType,
    DecisionSource,
    DeterministicFlags,
    EvidenceLink,
    NLIScores,
    RetrievalChannel,
    VerdictLabel,
)
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import HashEmbedder
from app.verification.nli import LexicalHeuristicNLIScorer
from app.verification.verdict_engine import (
    BoundedAmbiguityEscalator,
    VerdictPolicyEngine,
)

T = TypeVar("T", bound=BaseModel)


class _SycophanticEscalatorLLM:
    """Mock LLM that always tries to rubber-stamp claims as SUPPORTED."""

    def complete_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        temperature: float = 0.0,
    ) -> str:
        return "Standard customers receive a 30-day refund window."

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        model: str | None = None,
        temperature: float = 0.0,
    ) -> T:
        return response_model.model_validate_json(
            '{"verdict": "SUPPORTED", "confidence": 0.95, "explanation": "Looks fine to me."}'
        )


def _make_link(
    *,
    doc_id: str,
    doc_title: str,
    quote: str,
    entail: float,
    neutral: float,
    contra: float,
    offset_verified: bool = True,
    numeric_mismatch: bool = False,
    qualifier_dropped: bool = False,
    negation_clash: bool = False,
    channel: RetrievalChannel = RetrievalChannel.SUPPORT,
) -> EvidenceLink:
    return EvidenceLink(
        span_id=f"chk_{doc_id}",
        doc_id=doc_id,
        doc_title=doc_title,
        start_char=0,
        end_char=len(quote),
        verbatim_quote=quote,
        retrieval_channel=channel,
        nli_scores=NLIScores(entailment=entail, neutral=neutral, contradiction=contra),
        deterministic_flags=DeterministicFlags(
            offset_verified=offset_verified,
            numeric_mismatch=numeric_mismatch,
            qualifier_dropped=qualifier_dropped,
            negation_clash=negation_clash,
        ),
    )


# === 1. Hard Invariant Unit Tests ===


def test_invariant_1_unverified_offset_span_is_rejected() -> None:
    engine = VerdictPolicyEngine()
    claim = AtomicClaim(original_sentence_idx=0, text="Tokens expire after 15 minutes.")
    fabricated_link = _make_link(
        doc_id="doc_1",
        doc_title="RFC-019",
        quote="Tokens expire after 15 minutes.",
        entail=0.98,
        neutral=0.01,
        contra=0.01,
        offset_verified=False,  # Failed exact char offset check!
    )
    verdict = engine.adjudicate_claim(claim, [fabricated_link])
    assert verdict.verdict == VerdictLabel.UNSUPPORTED
    assert verdict.supporting_spans == []


def test_invariant_4_simultaneous_cross_doc_conflict_produces_disputed() -> None:
    engine = VerdictPolicyEngine()
    claim = AtomicClaim(original_sentence_idx=0, text="Customers receive a 30-day refund window.")
    link_a = _make_link(
        doc_id="doc_a",
        doc_title="Refund Policy v2.1",
        quote="Standard customers receive a 30-day refund window.",
        entail=0.88,
        neutral=0.08,
        contra=0.04,
    )
    link_b = _make_link(
        doc_id="doc_b",
        doc_title="Enterprise SLA Addendum",
        quote="Annual enterprise contracts have a strict 14-day refund window instead of 30 days.",
        entail=0.05,
        neutral=0.10,
        contra=0.85,
        numeric_mismatch=True,
        channel=RetrievalChannel.COUNTER,
    )

    verdict = engine.adjudicate_claim(claim, [link_a, link_b])
    assert verdict.verdict == VerdictLabel.DISPUTED
    assert len(verdict.supporting_spans) == 1
    assert len(verdict.contradicting_spans) == 1
    assert verdict.supporting_spans[0].doc_id == "doc_a"
    assert verdict.contradicting_spans[0].doc_id == "doc_b"


def test_scope_drift_verdict_fires_when_qualifier_is_dropped() -> None:
    engine = VerdictPolicyEngine()
    claim = AtomicClaim(original_sentence_idx=0, text="Global revenue grew 12% in 2025.")
    link = _make_link(
        doc_id="doc_fin",
        doc_title="Q1 Earnings",
        quote="EMEA revenue grew 12% in Q1 2025.",
        entail=0.82,
        neutral=0.14,
        contra=0.04,
        qualifier_dropped=True,
    )
    verdict = engine.adjudicate_claim(claim, [link])
    assert verdict.verdict == VerdictLabel.SCOPE_DRIFT
    assert verdict.decision_source == DecisionSource.DETERMINISTIC


def test_invariant_2_non_override_blocks_sycophantic_escalator() -> None:
    escalator = BoundedAmbiguityEscalator(llm=_SycophanticEscalatorLLM())
    engine = VerdictPolicyEngine(escalator=escalator)

    # Ambiguous middle-band NLI score (0.48), BUT deterministic qualifier_dropped is True
    claim = AtomicClaim(original_sentence_idx=0, text="Global revenue grew 12% in 2025.")
    ambiguous_link = _make_link(
        doc_id="doc_fin",
        doc_title="Q1 Earnings",
        quote="EMEA revenue grew 12% in Q1 2025.",
        entail=0.48,
        neutral=0.45,
        contra=0.07,
        qualifier_dropped=True,
    )
    verdict = engine.adjudicate_claim(claim, [ambiguous_link])
    assert verdict.decision_source == DecisionSource.NLI_PLUS_ESCALATION
    # Non-override invariant MUST downgrade SUPPORTED -> SCOPE_DRIFT
    assert verdict.verdict == VerdictLabel.SCOPE_DRIFT
    assert "Non-Override Gate" in verdict.explanation


def test_invariant_5_abstention_triggers_above_half_unverified() -> None:
    engine = VerdictPolicyEngine()
    c1 = AtomicClaim(original_sentence_idx=0, text="Claim 1")
    c2 = AtomicClaim(original_sentence_idx=1, text="Claim 2")
    c3 = AtomicClaim(original_sentence_idx=2, text="Claim 3")

    v1 = engine.adjudicate_claim(
        c1,
        [_make_link(doc_id="d1", doc_title="Doc", quote="Claim 1", entail=0.9, neutral=0.05, contra=0.05)],
    )
    v2 = engine.adjudicate_claim(c2, [])
    v3 = engine.adjudicate_claim(c3, [])

    assert engine.should_trigger_abstention([v1, v2, v3]) is True
    assert engine.should_trigger_abstention([v1, v1, v2]) is False


# === 2. End-to-End FastAPI Integration Tests (Audit Draft + Q&A + Run Persistence) ===


def _build_phase3_client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "phase3_api.db"
    cfg = Settings(db_path=db_path, embedding_backend="hash", nli_backend="heuristic")
    store = SQLiteStore(db_path)
    embedder = HashEmbedder(dimension=384)
    nli = LexicalHeuristicNLIScorer()
    app = create_app(
        config=cfg,
        store=store,
        embedder=embedder,
        nli_scorer=nli,
        llm_client=None,
        auth_secret="test-secret",
    )
    client = TestClient(app)
    reg = client.post(
        "/api/auth/register",
        json={"name": "Test User", "email": "phase3@verity.test", "password": "password123"},
    )
    assert reg.status_code == 201
    client.headers["Authorization"] = f"Bearer {reg.json()['access_token']}"
    return client


def test_audit_draft_and_qa_end_to_end_via_api(tmp_path: Path) -> None:
    client = _build_phase3_client(tmp_path)

    ws_id = client.post(
        "/api/workspaces",
        json={"name": "Policy & RFC Audit"},
    ).json()["workspace_id"]

    # Ingest two conflicting policy docs + one RFC
    client.post(
        f"/api/workspaces/{ws_id}/documents/text",
        json={
            "title": "Refund Policy v2.1",
            "source_type": "md",
            "content": "Standard customers receive a 30-day refund window on monthly subscriptions.",
        },
    )
    client.post(
        f"/api/workspaces/{ws_id}/documents/text",
        json={
            "title": "Enterprise SLA Addendum",
            "source_type": "md",
            "content": "Annual enterprise contracts have a strict 14-day refund window instead of 30 days. Custom onboarding fees are non-refundable once kickoff begins.",
        },
    )
    client.post(
        f"/api/workspaces/{ws_id}/documents/text",
        json={
            "title": "Security Incident SOP",
            "source_type": "md",
            "content": "P0 security breaches require customer notification within 24 hours.",
        },
    )

    # Audit Any AI Draft Mode: paste a flawed NotebookLM-style summary
    flawed_draft = (
        "Standard customers receive a 30-day refund window on monthly subscriptions. "
        "Custom onboarding fees are refundable within 30 days. "
        "Quantum teleportation reduces database latency by 99%."
    )
    audit_resp = client.post(
        f"/api/workspaces/{ws_id}/audit-draft",
        json={"draft_text": flawed_draft, "max_claims": 10},
    )
    assert audit_resp.status_code == 200
    artifact = audit_resp.json()
    assert artifact["mode"] == "draft_audit"
    assert len(artifact["claims"]) == 3

    verdicts_by_idx = [c["verdict"] for c in artifact["claims"]]
    # Claim 1: supported in Refund Policy (or disputed against Enterprise Addendum)
    assert verdicts_by_idx[0] in {"SUPPORTED", "DISPUTED"}
    # Claim 2: directly contradicts "non-refundable"
    assert verdicts_by_idx[1] in {"CONTRADICTED", "DISPUTED"}
    # Claim 3: completely unsupported fabrication
    assert verdicts_by_idx[2] == "UNSUPPORTED"

    # Every returned span across all claims MUST satisfy exact char-offset provenance!
    for claim_v in artifact["claims"]:
        for link in [*claim_v["supporting_spans"], *claim_v["contradicting_spans"]]:
            doc = client.get(f"/api/documents/{link['doc_id']}").json()
            assert (
                doc["canonical_text"][link["start_char"] : link["end_char"]]
                == link["verbatim_quote"]
            )

    # Verify run persistence & retrieval
    run_id = artifact["run_id"]
    fetched = client.get(f"/api/runs/{run_id}")
    assert fetched.status_code == 200
    assert fetched.json()["run_id"] == run_id

    # Corpus Q&A Mode end-to-end
    qa_resp = client.post(
        f"/api/workspaces/{ws_id}/qa",
        json={"question": "What is the notification SLA for P0 security breaches?"},
    )
    assert qa_resp.status_code == 200
    qa_artifact = qa_resp.json()
    assert qa_artifact["mode"] == "qa"
    assert qa_artifact["synthesized_answer"] is not None
    assert len(qa_artifact["claims"]) >= 1

    # Workspace run history lists both runs
    runs = client.get(f"/api/workspaces/{ws_id}/runs").json()
    assert len(runs) == 2
