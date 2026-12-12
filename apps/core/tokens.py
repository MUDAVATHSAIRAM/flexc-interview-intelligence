"""Secure single-use token helpers. Only SHA-256 hashes are persisted."""
import hashlib
import secrets


def generate_token() -> tuple[str, str]:
    """Return (raw_token, token_hash). Never store or log the raw token."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256((raw or "").encode("utf-8")).hexdigest()
