"""Internal-key check (02 §7, NFR5). Only Spring Boot knows the key, and the service listens on
127.0.0.1 only. Every endpoint depends on `require_internal_key`, so a request without the right
X-Internal-Key header gets 401 before any database work is done."""
import hmac
import os

from fastapi import HTTPException, Request, Security
from fastapi.security import APIKeyHeader

from fraudtrace import config

key_header = APIKeyHeader(name=config.API_KEY_HEADER, auto_error=False,
                          description="Shared secret between Spring Boot and the analytics service.")

PLACEHOLDERS = {"change-me", "changeme", "secret", "test"}


def configured_key(explicit: str = None) -> str:
    """The key from the argument or the environment (.env). Refuse to run with no key, a
    placeholder or a short key: an open analytics service would expose all transactions."""
    key = explicit if explicit is not None else os.environ.get(config.API_KEY_ENV, "")
    if key.strip().lower() in PLACEHOLDERS or len(key) < config.API_KEY_MIN_LENGTH:
        raise RuntimeError(f"{config.API_KEY_ENV} is missing, a placeholder or shorter than "
                           f"{config.API_KEY_MIN_LENGTH} characters. Set it in .env "
                           f"(e.g. `openssl rand -hex 32`).")
    return key


def require_internal_key(request: Request, supplied: str = Security(key_header)) -> None:
    expected = request.app.state.internal_key
    # compare_digest takes the same time whether the first or the last character differs,
    # so the key cannot be guessed one character at a time by measuring response times.
    if supplied is None or not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail=f"missing or wrong {config.API_KEY_HEADER} header")
