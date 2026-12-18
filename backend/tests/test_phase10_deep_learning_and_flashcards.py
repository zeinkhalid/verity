"""Phase 10 tests: Full-Module Flashcards (no 8-card cap / no duplicates),
Deep 'Little-by-Little' Guided Study Sheet, and ELI5 Concept Explainer.
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import HashEmbedder
from app.verification.nli import build_nli_scorer


def _build_client(tmp_path: Path) -> tuple[TestClient, dict[str, str]]:
    db_path = tmp_path / "phase10.db"
    cfg = Settings(
        db_path=db_path,
        embedding_backend="hash",
        nli_backend="heuristic",
    )
    app = create_app(
        config=cfg,
        store=SQLiteStore(db_path),
        embedder=HashEmbedder(dimension=384),
        nli_scorer=build_nli_scorer(backend="heuristic"),
    )
    client = TestClient(app)
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "James Tester",
            "email": "james@student.edu",
            "password": "study-password-123",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    return client, {"Authorization": f"Bearer {token}"}


def test_flashcards_support_large_full_module_and_no_duplicates(tmp_path: Path) -> None:
    client, headers = _build_client(tmp_path)
    ws = client.post(
        "/api/workspaces",
        json={"name": "Long Module Deck"},
        headers=headers,
    ).json()
    ws_id = ws["workspace_id"]

    # Create a multi-chapter module with 24 distinct factual sentences
    sections = []
    for chap in range(1, 5):
        lines = [f"## Chapter {chap}: Concept Block {chap}"]
        for item in range(1, 7):
            lines.append(
                f"In chapter {chap} principle {item}, synaptic efficiency increases by "
                f"{chap * 10 + item}% during consolidated slow-wave rest phases."
            )
        sections.append("\n".join(lines))

    client.post(
        f"/api/workspaces/{ws_id}/documents/text",
        json={
            "title": "Neuroscience Full Module",
            "source_type": "md",
            "content": "\n\n".join(sections),
        },
        headers=headers,
    )

    # First batch: request 12 cards (above the old 8-card limit)
    first = client.post(
        f"/api/workspaces/{ws_id}/flashcards/generate",
        json={"num_cards": 12, "coverage": "standard"},
        headers=headers,
    )
    assert first.status_code == 200
    first_cards = first.json()
    assert len(first_cards) == 12

    # Second batch ("+ Generate More"): request 10 more cards — should avoid duplicates
    second = client.post(
        f"/api/workspaces/{ws_id}/flashcards/generate",
        json={"num_cards": 10, "coverage": "standard"},
        headers=headers,
    )
    assert second.status_code == 200
    second_cards = second.json()
    assert len(second_cards) == 10

    first_fronts = {c["front"].strip().lower() for c in first_cards}
    second_fronts = {c["front"].strip().lower() for c in second_cards}
    assert first_fronts.isdisjoint(second_fronts)

    # Full-module mode on a fresh workspace auto-scales past 8 cards
    ws2 = client.post(
        "/api/workspaces",
        json={"name": "Auto Full Module"},
        headers=headers,
    ).json()
    ws2_id = ws2["workspace_id"]
    client.post(
        f"/api/workspaces/{ws2_id}/documents/text",
        json={
            "title": "Neuroscience Full Module",
            "source_type": "md",
            "content": "\n\n".join(sections),
        },
        headers=headers,
    )
    full_resp = client.post(
        f"/api/workspaces/{ws2_id}/flashcards/generate",
        json={"num_cards": 12, "coverage": "full"},
        headers=headers,
    )
    assert full_resp.status_code == 200
    full_cards = full_resp.json()
    assert len(full_cards) >= 15


def test_deep_guided_study_sheet_and_exact_citations(tmp_path: Path) -> None:
    client, headers = _build_client(tmp_path)
    loaded = client.post(
        "/api/demo-packs/sleep_memory_study/load",
        headers=headers,
    )
    assert loaded.status_code == 201
    ws_id = loaded.json()["workspace"]["workspace_id"]

    resp = client.post(
        f"/api/workspaces/{ws_id}/study-guide",
        json={"max_lessons": 6},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["workspace_id"] == ws_id
    assert data["overview"]
    assert len(data["lessons"]) >= 2

    for idx, lesson in enumerate(data["lessons"], start=1):
        assert lesson["lesson_number"] == idx
        assert lesson["title"]
        assert lesson["eli5_explanation"]
        assert lesson["deep_explanation"]
        assert len(lesson["step_by_step"]) >= 1
        assert lesson["memory_hook"]
        assert len(lesson["citations"]) >= 1
        for cit in lesson["citations"]:
            doc = client.get(f"/api/documents/{cit['doc_id']}", headers=headers).json()
            assert (
                doc["canonical_text"][cit["start_char"] : cit["end_char"]]
                == cit["source_quote"]
            )


def test_eli5_concept_explainer_returns_three_levels_and_exact_offsets(tmp_path: Path) -> None:
    client, headers = _build_client(tmp_path)
    loaded = client.post(
        "/api/demo-packs/sleep_memory_study/load",
        headers=headers,
    )
    assert loaded.status_code == 201
    ws_id = loaded.json()["workspace"]["workspace_id"]

    resp = client.post(
        f"/api/workspaces/{ws_id}/explain",
        json={"concept": "Hippocampal memory consolidation during sleep"},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["concept"] == "Hippocampal memory consolidation during sleep"
    assert data["one_liner"]
    assert data["eli5_analogy"]
    assert len(data["step_by_step"]) >= 1
    assert data["deep_dive"]
    assert data["exam_precision"]
    assert data["memory_hook"]
    assert data["common_misconception"]
    assert len(data["citations"]) >= 1

    for cit in data["citations"]:
        doc = client.get(f"/api/documents/{cit['doc_id']}", headers=headers).json()
        assert (
            doc["canonical_text"][cit["start_char"] : cit["end_char"]]
            == cit["source_quote"]
        )
