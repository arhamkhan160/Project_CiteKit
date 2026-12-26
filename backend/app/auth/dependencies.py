from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials

from app.config import get_settings
from app.db.supabase import get_supabase, security

settings = get_settings()

# Caches Supabase's signing keys and refetches them when they rotate
jwks_client = jwt.PyJWKClient(
    f"{settings.supabase_url}/auth/v1/.well-known/jwks.json"
)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """Verify the Supabase access token and return its user."""
    try:
        key = jwks_client.get_signing_key_from_jwt(credentials.credentials)
        payload = jwt.decode(
            credentials.credentials,
            key.key,
            algorithms=["ES256"],
            audience="authenticated",
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWKClientConnectionError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Authentication service unavailable"
        )
    except jwt.PyJWTError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {"id": payload["sub"], "email": payload.get("email", "")}


def require_project(supabase, project_id: UUID, user_id: str) -> dict:
    """Return the project, or 404 when it is missing or someone else's."""
    resp = (
        supabase.table("projects")
        .select("*")
        .eq("project_id", str(project_id))
        .eq("user_id", user_id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    return resp.data[0]


def require_thread(supabase, thread_id: UUID, user_id: str) -> dict:
    """Return the thread, or 404 when it is missing or someone else's."""
    resp = (
        supabase.table("thread")
        .select("*, projects!inner(user_id)")
        .eq("thread_id", str(thread_id))
        .eq("projects.user_id", user_id)
        .execute()
    )
    if not resp.data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Thread not found")
    return resp.data[0]


def owned_project(
    project_id: UUID,
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase),
) -> dict:
    return require_project(supabase, project_id, current_user["id"])


def owned_thread(
    thread_id: UUID,
    current_user: dict = Depends(get_current_user),
    supabase=Depends(get_supabase),
) -> dict:
    return require_thread(supabase, thread_id, current_user["id"])
