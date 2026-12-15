"""Phase 2 tests: LLM adapter routing, qualifier-preserving decomposition, dual retrieval, and deterministic gates."""

from __future__ import annotations

from pathlib import Path
from typing import TypeVar

import pytest
from pydantic import BaseModel

from app.config import Settings
from app.ingestion.service import IngestionService
from app.llm.adapter import normalize_gemini_model_chain, resolve_provider_endpoint
from app.models import (
    AtomicClaim,
    ClaimType,
    DocumentRecord,
    RetrievalChannel,
    RetrievedSpan,
    SourceType,
    WorkspaceRecord,
)
from app.retrieval.dual import DualEvidenceRetriever, build_counter_query
from app.retrieval.hybrid import HybridRetriever
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import HashEmbedder
from app.verification.decomposer import LLMClaimDecomposer, RuleBasedClaimDecomposer
from app.verification.deterministic_gates import (
    check_negation_clash,
    check_numeric_and_unit_consistency,
    check_qualifier_and_scope_drift,
    evaluate_deterministic_gates,
    locate_verbatim_quote,
    verify_exact_quote_offset,
)

T = TypeVar("T", bound=BaseModel)


class _FakeLLMClient:
    """Deterministic fake StructuredLLMClient for offline unit tests."""

    def __init__(self, json_response: str) -> None:
        self.json_response = json_response
        self.calls: list[dict[str, str]] = []

    def complete_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        temperature: float = 0.0,
    ) -> str:
        self.calls.append({"system": system_prompt, "user": user_prompt})
        return self.json_response

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        model: str | None = None,
        temperature: float = 0.0,
    ) -> T:
        self.calls.append({"system": system_prompt, "user": user_prompt})
        return response_model.model_validate_json(self.json_response)


# === 1. Provider Endpoint Resolution ===


def test_provider_endpoint_resolution_gemini_and_ollama(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    gem = resolve_provider_endpoint("gemini/gemini-2.5-flash")
    assert gem.base_url == "https://generativelanguage.googleapis.com/v1beta/openai"
    assert gem.model_name == "gemini-2.5-flash"
    assert gem.api_key == "test-gemini-key"

    monkeypatch.setenv("OLLAMA_API_BASE", "http://localhost:11434")
    oll = resolve_provider_endpoint("ollama/qwen2.5:14b")
    assert oll.base_url == "http://localhost:11434/v1"
    assert oll.model_name == "qwen2.5:14b"


def test_gemini_model_chain_auto_upgrades_deprecated_models() -> None:
    assert normalize_gemini_model_chain("gemini-2.5-flash") == [
        "gemini-4-hydrogen",
        "gemini-3.5-flash-lite",
    ]
    assert normalize_gemini_model_chain("gemini-2.0-flash") == [
        "gemini-4-hydrogen",
        "gemini-3.5-flash-lite",
    ]
    assert normalize_gemini_model_chain("gemini-4-hydrogen") == [
        "gemini-4-hydrogen",
        "gemini-3.5-flash-lite",
    ]
    assert normalize_gemini_model_chain("gemini-3.5-flash-lite") == [
        "gemini-3.5-flash-lite",
    ]


# === 2. Qualifier-Preserving Claim Decomposition ===


def test_rule_based_decomposer_preserves_conditionals_and_classifies() -> None:
    text = (
        "Throughput degrades under heavy load, unless caching is enabled. "
        "JWT access tokens must expire after 15 minutes in production."
    )
    claims = RuleBasedClaimDecomposer().decompose(text)
    assert len(claims) == 2

    # Critical anti-slop check: conditional "unless caching is enabled" stays attached
    assert "unless caching is enabled" in claims[0].text.lower()
    assert any("unless caching is enabled" in q.lower() for q in claims[0].qualifiers)
    assert claims[0].claim_type == ClaimType.CAUSAL

    assert claims[1].claim_type == ClaimType.NORMATIVE
    assert any("production" in q.lower() for q in claims[1].qualifiers)


def test_llm_decomposer_merges_structured_qualifiers() -> None:
    fake_payload = """
    {
      "claims": [
        {
          "original_sentence_idx": 0,
          "text": "Annual enterprise contracts have a 14-day refund window.",
          "qualifiers": ["for annual enterprise contracts"],
          "claim_type": "numeric"
        }
      ]
    }
    """
    decomposer = LLMClaimDecomposer(llm=_FakeLLMClient(fake_payload))
    claims = decomposer.decompose("Annual enterprise contracts have a 14-day refund window.")
    assert len(claims) == 1
    assert claims[0].claim_type == ClaimType.NUMERIC
    assert "for annual enterprise contracts" in claims[0].qualifiers


# === 3. Deterministic Gates (Offsets, Numbers, Units, Negation, Scope) ===


def test_exact_offset_gate_rejects_fabricated_or_paraphrased_quotes() -> None:
    canonical = "RFC-019 mandates that all JWT access tokens expire after 15 minutes."
    exact = "JWT access tokens expire after 15 minutes"
    loc = locate_verbatim_quote(canonical, exact)
    assert loc is not None
    assert verify_exact_quote_offset(canonical, loc[0], loc[1], exact) is True

    # Paraphrased / fabricated quote must fail exact offset check
    paraphrased = "JWT tokens expire in 15 mins"
    assert locate_verbatim_quote(canonical, paraphrased) is None
    assert verify_exact_quote_offset(canonical, loc[0], loc[1], paraphrased) is False


def test_numeric_and_unit_gate_catches_swaps_and_respects_unit_equivalences() -> None:
    # Swapped percentages (12% vs 15%) -> numeric mismatch
    num_m, unit_m, notes = check_numeric_and_unit_consistency(
        "Revenue grew 15% in Q1.", "Revenue grew 12% in Q1."
    )
    assert num_m is True
    assert unit_m is False
    assert notes

    # Swapped duration (60 minutes vs 15 minutes) -> numeric mismatch
    num_m, unit_m, _ = check_numeric_and_unit_consistency(
        "JWT access tokens expire after 60 minutes.",
        "All JWT access tokens must expire after 15 minutes.",
    )
    assert num_m is True
    assert unit_m is False

    # Equivalent normalized units (15 minutes == 900 seconds, 1 hour == 60 minutes) -> NO mismatch!
    num_m, unit_m, _ = check_numeric_and_unit_consistency(
        "JWT tokens expire after 15 minutes.",
        "JWT tokens expire after 900 seconds.",
    )
    assert num_m is False
    assert unit_m is False

    # Incompatible units with same number (24 days vs 24 hours) -> unit + numeric mismatch
    num_m, unit_m, notes = check_numeric_and_unit_consistency(
        "P0 breaches require notification within 24 days.",
        "P0 breaches require notification within 24 hours.",
    )
    assert num_m is True
    assert unit_m is True
    assert any("Unit mismatch" in n for n in notes)


def test_negation_clash_gate_detects_polarity_inversions() -> None:
    clash, notes = check_negation_clash(
        "Custom onboarding fees are refundable within 30 days.",
        "Custom onboarding fees are non-refundable once kickoff begins.",
    )
    assert clash is True
    assert any("refundable vs non-refundable" in n for n in notes)

    clash2, _ = check_negation_clash(
        "Method X improves accuracy across benchmarks.",
        "Method X degrades accuracy on out-of-domain benchmarks.",
    )
    assert clash2 is True

    # Unrelated sentences must not false-alarm
    clash3, _ = check_negation_clash(
        "Cats sleep during the afternoon.",
        "Servers are not restarted without approval.",
    )
    assert clash3 is False


def test_scope_and_qualifier_drift_gate_catches_dropped_restrictions() -> None:
    dropped, notes = check_qualifier_and_scope_drift(
        "Global revenue grew 12% in 2025.",
        "EMEA revenue grew 12% in Q1 2025.",
    )
    assert dropped is True
    assert any("Q1" in n and "EMEA" in n for n in notes)

    # Matching qualifiers should NOT trigger scope drift
    dropped_ok, _ = check_qualifier_and_scope_drift(
        "EMEA revenue grew 12% in Q1 2025.",
        "EMEA revenue grew 12% in Q1 2025.",
    )
    assert dropped_ok is False


def test_combined_deterministic_gate_flags_end_to_end() -> None:
    canonical = "Security SOP: P0 breaches require customer notification within 24 hours."
    doc = DocumentRecord(
        doc_id="doc_sop",
        workspace_id="ws_1",
        title="Security SOP",
        source_type=SourceType.MD,
        canonical_text=canonical,
        sha256="a" * 64,
    )
    span = RetrievedSpan(
        chunk_id="chk_1",
        doc_id=doc.doc_id,
        doc_title=doc.title,
        start_char=0,
        end_char=len(canonical),
        text=canonical,
        rrf_score=0.03,
    )
    claim = AtomicClaim(
        original_sentence_idx=0,
        text="All breaches require customer notification within 72 hours.",
        claim_type=ClaimType.NUMERIC,
    )
    flags = evaluate_deterministic_gates(claim, span, doc)
    assert flags.offset_verified is True
    assert flags.numeric_mismatch is True
    assert flags.qualifier_dropped is True  # Dropped P0 severity restriction


# === 4. Dual Evidence & Counter-Evidence Retrieval ===


def test_dual_retriever_surfaces_opposing_document_via_counter_channel(tmp_path: Path) -> None:
    db_path = tmp_path / "dual_test.db"
    store = SQLiteStore(db_path)
    embedder = HashEmbedder(dimension=384)
    cfg = Settings(
        db_path=db_path,
        chunk_target_chars=140,
        chunk_max_chars=220,
        chunk_overlap_sentences=0,
    )
    ingest = IngestionService(store=store, embedder=embedder, config=cfg)
    hybrid = HybridRetriever(store=store, embedder=embedder)
    dual = DualEvidenceRetriever(hybrid_retriever=hybrid)

    ws = store.create_workspace(WorkspaceRecord(name="RFC Audit"))

    doc_support = ingest.ingest_text(
        ws.workspace_id,
        "RFC-012 Legacy Auth",
        (
            "RFC-012 specifies that JWT access tokens remain valid for 60 minutes. "
            "Standard web sessions renew tokens every 60 minutes automatically."
        ),
    )
    doc_contra = ingest.ingest_text(
        ws.workspace_id,
        "RFC-019 Security Override",
        (
            "Security Override Exception: However, RFC-019 supersedes RFC-012 and mandates "
            "that JWT access tokens must expire after 15 minutes instead of 60 minutes."
        ),
    )

    claim = AtomicClaim(
        original_sentence_idx=0,
        text="JWT access tokens remain valid for 60 minutes.",
        claim_type=ClaimType.NUMERIC,
    )
    counter_q = build_counter_query(claim)
    assert "60" not in counter_q  # Bare numbers dropped so opposing numbers aren't penalized
    assert "override" in counter_q

    candidates = dual.retrieve_for_claim(
        ws.workspace_id,
        claim,
        support_k=4,
        counter_k=4,
        max_per_doc=2,
        max_total=6,
    )

    doc_ids_found = {c.span.doc_id for c in candidates}
    assert doc_support.document.doc_id in doc_ids_found
    assert doc_contra.document.doc_id in doc_ids_found
    assert any(c.channel in {RetrievalChannel.SUPPORT, RetrievalChannel.COUNTER} for c in candidates)
