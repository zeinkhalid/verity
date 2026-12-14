"""Built-in local authentication: salted scrypt password hashing and HS256 JWT tokens.

Uses Python's standard library (`hashlib.scrypt`, `hmac`, `secrets`) so there are
zero external crypto wheel/C-compiler dependencies and constant-time verification.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

import httpx


class AuthError(ValueError):
    """Raised when token verification or authentication fails."""


# === Password Hashing (Salted scrypt) ===

_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


def hash_password(password: str) -> str:
    """Hash a plaintext password using a random 16-byte salt and scrypt."""
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored `scrypt$salt$hash` string."""
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False
    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False

    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=len(expected),
    )
    return hmac.compare_digest(derived, expected)


# === Signed HS256 JWT Bearer Tokens ===


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * ((4 - len(segment) % 4) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def resolve_auth_secret(data_dir: Path) -> str:
    """Resolve signing secret from VERITY_AUTH_SECRET or a persisted local secret file."""
    env_secret = os.getenv("VERITY_AUTH_SECRET", "").strip()
    if env_secret:
        return env_secret

    secret_file = data_dir / ".auth_secret"
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    if secret_file.exists():
        existing = secret_file.read_text(encoding="utf-8").strip()
        if existing:
            return existing

    generated = secrets.token_urlsafe(48)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


def create_access_token(
    *,
    user_id: str,
    email: str,
    secret: str,
    expires_in_seconds: int = 60 * 60 * 24 * 7,
) -> str:
    """Create a signed HS256 JWT access token."""
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "email": email,
        "iat": now,
        "exp": now + expires_in_seconds,
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def verify_access_token(token: str, *, secret: str) -> dict[str, object]:
    """Validate HS256 JWT signature and expiration; return decoded payload."""
    parts = token.strip().split(".")
    if len(parts) != 3:
        raise AuthError("Malformed access token.")

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    try:
        provided_sig = _b64url_decode(sig_b64)
    except Exception as exc:
        raise AuthError("Invalid token signature encoding.") from exc

    if not hmac.compare_digest(expected_sig, provided_sig):
        raise AuthError("Invalid token signature.")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise AuthError("Corrupted token payload.") from exc

    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or int(time.time()) >= int(exp):
        raise AuthError("Access token has expired.")

    if not payload.get("sub"):
        raise AuthError("Token missing subject.")

    return payload


# === Google Identity Services ID-Token Verification ===


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    name: str


def verify_google_id_token(
    id_token: str,
    *,
    expected_client_id: str,
    timeout_seconds: float = 10.0,
) -> GoogleIdentity:
    """Verify a Google Identity Services ID token against Google's tokeninfo endpoint.

    Strictly checks audience (`aud`), issuer (`iss`), and `email_verified` so tokens
    issued for other apps or unverified emails are rejected.
    """
    if not expected_client_id.strip():
        raise AuthError("Google Sign-In is not configured on this server.")

    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": id_token},
            )
    except httpx.HTTPError as exc:
        raise AuthError(f"Could not contact Google verification service: {exc}") from exc

    if resp.status_code != 200:
        raise AuthError("Invalid or expired Google ID token.")

    data = resp.json()
    if data.get("aud") != expected_client_id.strip():
        raise AuthError("Google token audience mismatch.")

    if data.get("iss") not in {"https://accounts.google.com", "accounts.google.com"}:
        raise AuthError("Invalid Google token issuer.")

    email_verified = data.get("email_verified")
    if email_verified not in {True, "true", "True"}:
        raise AuthError("Google account email is not verified.")

    email = str(data.get("email", "")).strip().lower()
    sub = str(data.get("sub", "")).strip()
    if not email or not sub:
        raise AuthError("Google token missing required identity fields.")

    name = str(data.get("name") or email.split("@")[0]).strip()
    return GoogleIdentity(sub=sub, email=email, name=name)
