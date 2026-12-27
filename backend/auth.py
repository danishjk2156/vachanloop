"""Supabase Bearer JWT authentication dependency for multi-tenant isolation."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from backend.config import get_settings
from backend.db import database

_bearer = HTTPBearer(auto_error=False)


def decode_supabase_jwt(token: str, secret: str) -> dict[str, Any]:
    """Verify and decode a Supabase HS256 JWT token."""
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            options={"verify_aud": False},
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc

    sub = payload.get("sub")
    if not sub or not isinstance(sub, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim.",
        )
    return payload


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict[str, Any]:
    """Authenticate the caller via Supabase Bearer JWT and return the local user row.

    WHY: Fails closed with HTTP 401 when no valid token is presented so unauthenticated
    callers cannot access tenant data or burn Sarvam credits.
    """
    settings = get_settings()

    if settings.auth_disabled and not settings.supabase_jwt_secret:
        return await database.get_or_create_user(
            supabase_uid="local-dev-user",
            email="dev@local.vachanloop",
        )

    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token.",
        )

    if not settings.supabase_jwt_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured on the server.",
        )

    payload = decode_supabase_jwt(credentials.credentials, settings.supabase_jwt_secret)
    return await database.get_or_create_user(
        supabase_uid=payload["sub"],
        email=str(payload.get("email") or ""),
    )
