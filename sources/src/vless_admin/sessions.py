"""Signed-cookie sessions backed by the `sessions` Postgres table.

The cookie only ever carries an opaque, itsdangerous-signed session id — the
signature guards against tampering and enforces a hard max-age at the edge,
while the Postgres row remains the source of truth for revocation (deleted
immediately on logout, regardless of how long the signed cookie itself would
otherwise still verify).
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from .db import (
    session_create,
    session_delete,
    session_delete_for_subject,
    session_get,
)

SITE_COOKIE_NAME = "site_session"
SITE_SESSION_TTL = timedelta(days=7)
# `sessions.kind` column value; the admin panel has no session of its own
# since it is gated by the portal (see `require_admin` in app.py).
SESSION_KIND = "site"

_serializer: URLSafeTimedSerializer | None = None


def init_sessions(secret_key: str) -> None:
    """Initialise the cookie signer. Must be called once at startup."""
    global _serializer
    # itsdangerous signs with HMAC-SHA-1 unless told otherwise.
    _serializer = URLSafeTimedSerializer(
        secret_key,
        salt="vless-admin-session",
        signer_kwargs={"digest_method": hashlib.sha256},
    )


async def create_session(
    response: Response, *, subject: str, cookie_secure: bool
) -> None:
    """Create a session row and set its signed cookie on `response`."""
    session_id = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + SITE_SESSION_TTL
    await session_create(session_id, SESSION_KIND, subject, expires_at)
    signed = _serializer.dumps(session_id)
    response.set_cookie(
        SITE_COOKIE_NAME,
        signed,
        max_age=int(SITE_SESSION_TTL.total_seconds()),
        httponly=True,
        secure=cookie_secure,
        samesite="lax",
        path="/",
    )


async def resolve_session(cookie_value: str | None) -> str | None:
    """Return the session's subject (the account email), or None if invalid/expired."""
    if not cookie_value:
        return None
    try:
        session_id = _serializer.loads(
            cookie_value, max_age=int(SITE_SESSION_TTL.total_seconds())
        )
    except (BadSignature, SignatureExpired):
        return None
    session = await session_get(session_id, SESSION_KIND)
    if session is None:
        return None
    return session.subject


async def destroy_session(response: Response, cookie_value: str | None) -> None:
    """Delete the session row (if any) and clear its cookie on `response`."""
    if cookie_value:
        try:
            session_id = _serializer.loads(cookie_value)
        except (BadSignature, SignatureExpired):
            session_id = None
        if session_id:
            # Log out everywhere: a stolen cookie must not outlive the logout.
            session = await session_get(session_id, SESSION_KIND)
            if session is not None:
                await session_delete_for_subject(session.subject)
            await session_delete(session_id)
    response.delete_cookie(SITE_COOKIE_NAME, path="/")
