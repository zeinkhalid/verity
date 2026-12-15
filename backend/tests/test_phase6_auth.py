"""Security tests for VERITY authentication: scrypt hashing, HS256 JWT tokens, 401 guards, and cross-user isolation."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.auth import (
    AuthError,
    GoogleIdentity,
    create_access_token,
    hash_password,
    verify_access_token,
    verify_password,
)
from app.config import Settings
from app.main import create_app
from app.storage.sqlite_store import SQLiteStore
from app.storage.vector_store import HashEmbedder
from app.verification.nli import LexicalHeuristicNLIScorer


def _make_app_client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "auth_test.db"
    cfg = Settings(
        db_path=db_path,
        embedding_backend="hash",
        nli_backend="heuristic",
        google_client_id="",
    )
    store = SQLiteStore(db_path)
    app = create_app(
        config=cfg,
        store=store,
        embedder=HashEmbedder(dimension=384),
        nli_scorer=LexicalHeuristicNLIScorer(),
        llm_client=None,
        auth_secret="unit-test-secret-key",
    )
    return TestClient(app)


def test_scrypt_password_hashing_uses_unique_salts_and_verifies() -> None:
    h1 = hash_password("verity-secret")
    h2 = hash_password("verity-secret")
    assert h1 != h2  # Unique per-hash random salt
    assert verify_password("verity-secret", h1) is True
    assert verify_password("wrong-password", h1) is False


def test_jwt_token_verifies_and_rejects_tampering_or_expiry() -> None:
    tok = create_access_token(user_id="usr_123", email="a@b.com", secret="s3cr3t")
    payload = verify_access_token(tok, secret="s3cr3t")
    assert payload["sub"] == "usr_123"

    with pytest.raises(AuthError):
        verify_access_token(tok + "tampered", secret="s3cr3t")

    expired = create_access_token(
        user_id="usr_123", email="a@b.com", secret="s3cr3t", expires_in_seconds=-5
    )
    with pytest.raises(AuthError, match="expired"):
        verify_access_token(expired, secret="s3cr3t")


def test_register_login_401_guards_and_strict_cross_user_isolation(tmp_path: Path) -> None:
    client = _make_app_client(tmp_path)

    # Unauthenticated access to protected routes must fail with 401
    assert client.get("/api/workspaces").status_code == 401
    assert client.get("/api/auth/me").status_code == 401

    # Register User A
    reg_a = client.post(
        "/api/auth/register",
        json={"name": "Alice", "email": "alice@uni.edu", "password": "passwordA"},
    )
    assert reg_a.status_code == 201
    token_a = reg_a.json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # Duplicate email must fail with 409
    dup = client.post(
        "/api/auth/register",
        json={"name": "Alice Clone", "email": "ALICE@uni.edu", "password": "passwordA"},
    )
    assert dup.status_code == 409

    # Wrong password login fails with 401; valid login succeeds
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "alice@uni.edu", "password": "wrong"},
        ).status_code
        == 401
    )
    login_a = client.post(
        "/api/auth/login",
        json={"email": "alice@uni.edu", "password": "passwordA"},
    )
    assert login_a.status_code == 200
    assert client.get("/api/auth/me", headers=headers_a).json()["email"] == "alice@uni.edu"

    # Alice automatically starts with her own blank "My Notebook"
    ws_list_a = client.get("/api/workspaces", headers=headers_a).json()
    assert len(ws_list_a) == 1
    ws_a_id = ws_list_a[0]["workspace_id"]

    # Alice ingests a private doc, audits a draft, and saves a note
    doc_a = client.post(
        f"/api/workspaces/{ws_a_id}/documents/text",
        headers=headers_a,
        json={"title": "Private Notes", "content": "Alice's secret thesis data is 42%."},
    ).json()["document"]
    run_a = client.post(
        f"/api/workspaces/{ws_a_id}/audit-draft",
        headers=headers_a,
        json={"draft_text": "Alice's secret thesis data is 42%."},
    ).json()
    client.post(
        f"/api/workspaces/{ws_a_id}/notes",
        headers=headers_a,
        json={"title": "Secret", "content": "Private takeaway"},
    )

    # Register User B (Bob)
    reg_b = client.post(
        "/api/auth/register",
        json={"name": "Bob", "email": "bob@uni.edu", "password": "passwordB"},
    )
    assert reg_b.status_code == 201
    headers_b = {"Authorization": f"Bearer {reg_b.json()['access_token']}"}

    # Strict Cross-User Isolation: Bob cannot see or touch ANY of Alice's data!
    ws_list_b = client.get("/api/workspaces", headers=headers_b).json()
    assert all(w["workspace_id"] != ws_a_id for w in ws_list_b)
    assert client.get(f"/api/workspaces/{ws_a_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/workspaces/{ws_a_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/documents/{doc_a['doc_id']}", headers=headers_b).status_code == 404
    assert client.get(f"/api/runs/{run_a['run_id']}", headers=headers_b).status_code == 404
    assert client.get(f"/api/workspaces/{ws_a_id}/notes", headers=headers_b).status_code == 404


def test_google_oauth_sign_in_and_security_checks(tmp_path: Path) -> None:
    # 1. Unconfigured Google Client ID returns google_enabled=False and 503 on login
    client_disabled = _make_app_client(tmp_path / "disabled")
    prov = client_disabled.get("/api/auth/providers").json()
    assert prov["google_enabled"] is False
    assert (
        client_disabled.post(
            "/api/auth/google",
            json={"id_token": "x" * 30},
        ).status_code
        == 503
    )

    # 2. Configured Google Client ID with injected verifier
    db_path = tmp_path / "google_auth.db"
    cfg = Settings(
        db_path=db_path,
        embedding_backend="hash",
        nli_backend="heuristic",
        google_client_id="test-google-client-id.apps.googleusercontent.com",
    )

    def _fake_google_verifier(id_token: str, expected_client_id: str) -> GoogleIdentity:
        assert expected_client_id == "test-google-client-id.apps.googleusercontent.com"
        if id_token == "valid-google-jwt-token-123456":
            return GoogleIdentity(
                sub="google-sub-999",
                email="googleuser@gmail.com",
                name="Google Student",
            )
        raise AuthError("Google token audience mismatch.")

    app = create_app(
        config=cfg,
        store=SQLiteStore(db_path),
        embedder=HashEmbedder(dimension=384),
        nli_scorer=LexicalHeuristicNLIScorer(),
        llm_client=None,
        auth_secret="google-test-secret",
        google_verifier=_fake_google_verifier,
    )
    client = TestClient(app)

    prov_on = client.get("/api/auth/providers").json()
    assert prov_on["google_enabled"] is True
    assert prov_on["google_client_id"] == "test-google-client-id.apps.googleusercontent.com"

    # Bad Google token rejected with 401
    assert (
        client.post(
            "/api/auth/google",
            json={"id_token": "tampered-wrong-aud-token-123456"},
        ).status_code
        == 401
    )

    # First valid Google sign-in creates user + starter notebook
    res1 = client.post(
        "/api/auth/google",
        json={"id_token": "valid-google-jwt-token-123456"},
    )
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["user"]["email"] == "googleuser@gmail.com"
    headers = {"Authorization": f"Bearer {body1['access_token']}"}
    workspaces = client.get("/api/workspaces", headers=headers).json()
    assert len(workspaces) == 1
    assert workspaces[0]["name"] == "My Notebook"

    # Second Google sign-in reuses the exact same user account
    res2 = client.post(
        "/api/auth/google",
        json={"id_token": "valid-google-jwt-token-123456"},
    )
    assert res2.status_code == 200
    assert res2.json()["user"]["user_id"] == body1["user"]["user_id"]

    # Password login on an OAuth-only account must always fail with 401
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "googleuser@gmail.com", "password": "any-password"},
        ).status_code
        == 401
    )


def test_google_sign_in_triggers_editorial_email_with_zein_ps_note(tmp_path: Path) -> None:
    from app.email_service import build_login_email_content

    sent: list[tuple[str, str, str, bool]] = []

    def _capture_email(to_email: str, name: str, method: str, is_new: bool) -> bool:
        sent.append((to_email, name, method, is_new))
        return True

    db_path = tmp_path / "email_notify.db"
    cfg = Settings(
        db_path=db_path,
        embedding_backend="hash",
        nli_backend="heuristic",
        google_client_id="email-test-client.apps.googleusercontent.com",
    )

    def _fake_google_verifier(id_token: str, expected_client_id: str) -> GoogleIdentity:
        return GoogleIdentity(
            sub="google-sub-email",
            email="student@gmail.com",
            name="Alex Rivera",
        )

    app = create_app(
        config=cfg,
        store=SQLiteStore(db_path),
        embedder=HashEmbedder(dimension=384),
        nli_scorer=LexicalHeuristicNLIScorer(),
        llm_client=None,
        auth_secret="email-test-secret",
        google_verifier=_fake_google_verifier,
        email_sender=_capture_email,
    )
    client = TestClient(app)

    # First sign-in triggers welcome email (is_new=True)
    r1 = client.post("/api/auth/google", json={"id_token": "x" * 30})
    assert r1.status_code == 200
    assert sent[-1] == ("student@gmail.com", "Alex Rivera", "Google Sign-In", True)

    # Second sign-in triggers returning sign-in confirmation (is_new=False)
    r2 = client.post("/api/auth/google", json={"id_token": "x" * 30})
    assert r2.status_code == 200
    assert sent[-1] == ("student@gmail.com", "Alex Rivera", "Google Sign-In", False)

    # Verify editorial HTML & plain text content includes Zein Khalid's P.S. note
    subject, plain, html_body = build_login_email_content(
        user_name="Alex Rivera",
        user_email="student@gmail.com",
        auth_method="Google Sign-In",
        is_new_user=False,
    )
    assert "verity" in subject.lower()
    assert "Zein Khalid" in plain
    assert "personal project" in plain.lower()
    assert "Zein Khalid" in html_body
    assert "Open Workspace" in html_body
    assert "#FAF9F6" in html_body and "#1E221A" in html_body
