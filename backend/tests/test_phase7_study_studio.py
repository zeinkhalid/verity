"""Tests for Student Study Studio: source-locked Practice Quizzes & Active-Recall Flashcards."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import HashEmbedder
from app.verification.nli import LexicalHeuristicNLIScorer


def _build_student_client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "study_studio.db"
    cfg = Settings(db_path=db_path, embedding_backend="hash", nli_backend="heuristic")
    app = create_app(
        config=cfg,
        store=SQLiteStore(db_path),
        embedder=HashEmbedder(dimension=384),
        nli_scorer=LexicalHeuristicNLIScorer(),
        llm_client=None,
        auth_secret="study-secret",
    )
    client = TestClient(app)
    reg = client.post(
        "/api/auth/register",
        json={"name": "Mia", "email": "mia@uni.edu", "password": "password123"},
    )
    assert reg.status_code == 201
    client.headers["Authorization"] = f"Bearer {reg.json()['access_token']}"
    return client


def test_practice_quiz_and_flashcards_are_source_locked_and_persisted(tmp_path: Path) -> None:
    client = _build_student_client(tmp_path)

    ws_id = client.get("/api/workspaces").json()[0]["workspace_id"]
    client.post(
        f"/api/workspaces/{ws_id}/documents/text",
        json={
            "title": "Biology Lecture 4.md",
            "content": (
                "# Sleep & Memory\n\n"
                "Sleep deprivation impairs hippocampal encoding by up to 40% the next day. "
                "Slow-wave sleep spindle density strongly correlates with declarative word-pair retention. "
                "Brief 20-minute naps restore baseline recall after mild sleep restriction."
            ),
        },
    )

    # 1. Generate Practice Quiz
    quiz_resp = client.post(
        f"/api/workspaces/{ws_id}/quiz",
        json={"num_questions": 3},
    )
    assert quiz_resp.status_code == 200
    quiz = quiz_resp.json()
    assert len(quiz["questions"]) == 3

    for q in quiz["questions"]:
        assert len(q["options"]) == 4
        assert 0 <= q["correct_index"] < 4
        doc = client.get(f"/api/documents/{q['source_doc_id']}").json()
        assert doc["canonical_text"][q["start_char"] : q["end_char"]] == q["source_quote"]

    # Quiz persisted in SQLite
    quizzes = client.get(f"/api/workspaces/{ws_id}/quizzes").json()
    assert len(quizzes) == 1
    assert quizzes[0]["quiz_id"] == quiz["quiz_id"]

    # 2. Generate Flashcards & toggle mastery
    fc_resp = client.post(
        f"/api/workspaces/{ws_id}/flashcards/generate",
        json={"num_cards": 3},
    )
    assert fc_resp.status_code == 200
    cards = fc_resp.json()
    assert len(cards) == 3

    for c in cards:
        doc = client.get(f"/api/documents/{c['source_doc_id']}").json()
        assert doc["canonical_text"][c["start_char"] : c["end_char"]] == c["source_quote"]

    first_id = cards[0]["card_id"]
    patch_resp = client.patch(
        f"/api/workspaces/{ws_id}/flashcards/{first_id}",
        json={"mastered": True},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["mastered"] is True

    # Delete flashcard
    assert client.delete(f"/api/workspaces/{ws_id}/flashcards/{first_id}").status_code == 204
    remaining = client.get(f"/api/workspaces/{ws_id}/flashcards").json()
    assert len(remaining) == 2


def test_writing_studio_analyze_and_polish_improves_naturalness(tmp_path: Path) -> None:
    client = _build_student_client(tmp_path)

    robotic_draft = (
        "In today's fast-paced world, it is important to note that sleep plays a crucial role in memory. "
        "Moreover, researchers delve into a multifaceted tapestry of neural processes in order to utilize new data. "
        "In conclusion, this ever-evolving study serves as a testament to why students must sleep."
    )

    analyze_resp = client.post("/api/writing/analyze", json={"text": robotic_draft})
    assert analyze_resp.status_code == 200
    before = analyze_resp.json()
    assert before["metrics"]["cliche_count"] >= 5
    assert before["naturalness_score"] < 65
    for flag in before["flags"]:
        assert (
            robotic_draft[flag["start_char"] : flag["end_char"]].strip().lower()
            == flag["flagged_text"].lower()
        )

    polish_resp = client.post(
        "/api/writing/polish",
        json={"text": robotic_draft, "tone": "natural"},
    )
    assert polish_resp.status_code == 200
    polished = polish_resp.json()
    assert polished["after_analysis"]["metrics"]["cliche_count"] < before["metrics"]["cliche_count"]
    assert polished["after_analysis"]["naturalness_score"] > before["naturalness_score"]
    assert "delve into" not in polished["polished_text"].lower()
