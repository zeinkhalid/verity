"""Phase 9 tests: SM-2 Spaced Repetition, Feynman Explain-It-Back Grader, and PostgresStore parity."""

from __future__ import annotations

import inspect
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.storage.postgres_store import PostgresStore, sanitize_pg_tsquery
from app.storage.sqlite_store import SQLiteStore, compute_sm2_schedule
from app.storage.vector_store import HashEmbedder
from app.verification.nli import build_nli_scorer


def _build_client(tmp_path: Path) -> tuple[TestClient, dict[str, str]]:
    db_path = tmp_path / "phase9.db"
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
            "name": "Exam Student",
            "email": "feynman@student.edu",
            "password": "study-password-123",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    return client, {"Authorization": f"Bearer {token}"}


def test_sm2_spaced_repetition_schedule_and_flashcard_rating_api(tmp_path: Path) -> None:
    # Pure SM-2 schedule checks
    r1, ivl1, ef1, _, m1 = compute_sm2_schedule(
        repetitions=0, interval_days=0.0, ease_factor=2.5, rating="good"
    )
    assert r1 == 1 and ivl1 == 1.0 and m1 is False

    r2, ivl2, _, _, m2 = compute_sm2_schedule(
        repetitions=r1, interval_days=ivl1, ease_factor=ef1, rating="good"
    )
    assert r2 == 2 and ivl2 == 6.0 and m2 is True

    r3, ivl3, ef3, _, m3 = compute_sm2_schedule(
        repetitions=r2, interval_days=ivl2, ease_factor=2.5, rating="again"
    )
    assert r3 == 0 and ivl3 == 0.0 and ef3 < 2.5 and m3 is False

    # End-to-end API rating flow
    client, headers = _build_client(tmp_path)
    ws = client.post(
        "/api/workspaces",
        json={"name": "BIO 201 SM-2"},
        headers=headers,
    ).json()
    ws_id = ws["workspace_id"]

    client.post(
        f"/api/workspaces/{ws_id}/documents/text",
        json={
            "title": "Sleep Lecture",
            "source_type": "md",
            "content": (
                "Sleep deprivation reduces hippocampal memory encoding by 40 percent the following day. "
                "A full 90-minute nap cycle restores slow-wave spindle density after total sleep loss."
            ),
        },
        headers=headers,
    )

    gen = client.post(
        f"/api/workspaces/{ws_id}/flashcards/generate",
        json={"num_cards": 2},
        headers=headers,
    )
    assert gen.status_code == 200
    cards = gen.json()
    assert len(cards) >= 1
    card_id = cards[0]["card_id"]

    # Rate "good" once -> interval 1 day, repetitions 1
    patch1 = client.patch(
        f"/api/workspaces/{ws_id}/flashcards/{card_id}",
        json={"rating": "good"},
        headers=headers,
    )
    assert patch1.status_code == 200
    body1 = patch1.json()
    assert body1["repetitions"] == 1
    assert body1["interval_days"] == 1.0
    assert body1["next_review_at"] is not None

    # Rate "easy" -> mastered=True, interval >= 4 days
    patch2 = client.patch(
        f"/api/workspaces/{ws_id}/flashcards/{card_id}",
        json={"rating": "easy"},
        headers=headers,
    )
    assert patch2.status_code == 200
    body2 = patch2.json()
    assert body2["mastered"] is True
    assert body2["interval_days"] >= 4.0


def test_feynman_explain_it_back_grades_recall_with_exact_source_offsets(tmp_path: Path) -> None:
    client, headers = _build_client(tmp_path)
    loaded = client.post(
        "/api/demo-packs/sleep_memory_study/load",
        headers=headers,
    )
    assert loaded.status_code == 201
    ws_id = loaded.json()["workspace"]["workspace_id"]

    resp = client.post(
        f"/api/workspaces/{ws_id}/feynman",
        json={
            "topic": "Naps and sleep deprivation",
            "student_explanation": (
                "Sleep deprivation reduces hippocampal memory encoding by 40 percent. "
                "Naps under 30 minutes show no statistically significant recovery after full sleep deprivation, "
                "while 90-minute cycles restore slow-wave spindle density."
            ),
        },
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert 0 <= data["score"] <= 100
    assert data["readiness_label"]
    assert data["verdict_summary"]
    assert len(data["nailed_points"]) + len(data["missed_points"]) >= 1

    # Verify exact character-offset provenance on every linked feedback point
    for pt in [*data["nailed_points"], *data["missed_points"], *data["inaccuracies"]]:
        if pt["source_doc_id"] is not None:
            doc = client.get(f"/api/documents/{pt['source_doc_id']}", headers=headers).json()
            assert (
                doc["canonical_text"][pt["start_char"] : pt["end_char"]]
                == pt["source_quote"]
            )


def test_postgres_store_has_full_method_parity_with_sqlite_store() -> None:
    sqlite_methods = {
        name
        for name, _ in inspect.getmembers(SQLiteStore, predicate=inspect.isfunction)
        if not name.startswith("_")
    }
    pg_methods = {
        name
        for name, _ in inspect.getmembers(PostgresStore, predicate=inspect.isfunction)
        if not name.startswith("_")
    }
    assert sqlite_methods.issubset(pg_methods)
    assert sanitize_pg_tsquery("Sleep & Memory (p = 0.42)!") == "sleep | memory | p | 0 | 42"
