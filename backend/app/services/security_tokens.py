"""Pure-stdlib password hashing (scrypt) and HS256 JWT token utilities."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any


class TokenValidationError(ValueError):
    """Raised when a Bearer JWT is malformed, tampered with, or expired."""


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode((segment + padding).encode("ascii"))


def hash_password(password: str) -> str:
    """Hash a plaintext password using salted scrypt."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = os.urandom(16)
    n, r, p = 16384, 8, 1
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${_b64url_encode(salt)}${_b64url_encode(digest)}"


def verify_password(password: str, encoded_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash in constant time."""
    if not password or not encoded_hash:
        return False
    try:
        scheme, n_s, r_s, p_s, salt_b64, digest_b64 = encoded_hash.split("$", 5)
        if scheme != "scrypt":
            return False
        salt = _b64url_decode(salt_b64)
        expected = _b64url_decode(digest_b64)
        computed = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(computed, expected)
    except Exception:
        return False


def create_access_token(
    *,
    user_id: int,
    email: str,
    role: str,
    secret_key: str,
    expire_minutes: int = 60,
) -> str:
    """Sign an HS256 JWT access token."""
    if not secret_key:
        raise ValueError("JWT signing secret must not be empty.")
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "iat": now,
        "exp": now + (expire_minutes * 60),
    }
    encoded_header = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    encoded_payload = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{encoded_header}.{encoded_payload}".encode("ascii")
    sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{encoded_header}.{encoded_payload}.{_b64url_encode(sig)}"


def decode_access_token(token: str, *, secret_key: str) -> dict[str, Any]:
    """Verify signature and expiry of an HS256 JWT and return its claims."""
    if not token or not secret_key:
        raise TokenValidationError("Missing token or signing key.")
    parts = token.split(".")
    if len(parts) != 3:
        raise TokenValidationError("Malformed JWT structure.")

    encoded_header, encoded_payload, encoded_sig = parts
    signing_input = f"{encoded_header}.{encoded_payload}".encode("ascii")
    expected_sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    try:
        provided_sig = _b64url_decode(encoded_sig)
    except Exception as exc:
        raise TokenValidationError("Invalid JWT signature encoding.") from exc

    if not hmac.compare_digest(provided_sig, expected_sig):
        raise TokenValidationError("Invalid JWT signature.")

    try:
        header = json.loads(_b64url_decode(encoded_header).decode("utf-8"))
        payload = json.loads(_b64url_decode(encoded_payload).decode("utf-8"))
    except Exception as exc:
        raise TokenValidationError("Invalid JWT JSON payload.") from exc

    if header.get("alg") != "HS256":
        raise TokenValidationError("Unsupported JWT algorithm.")

    exp = payload.get("exp")
    if not isinstance(exp, int) or exp < int(time.time()):
        raise TokenValidationError("JWT token has expired.")

    return dict(payload)
