from functools import lru_cache

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client, ClientOptions, create_client

from app.config import get_settings

settings = get_settings()
security = HTTPBearer()


def new_client(access_token: str | None = None) -> Client:
    """
    Create a fresh anon client, acting as the token's user when one is given.

    Never share one of these between requests: signing in or refreshing a
    session changes which user the client's database calls run as.
    """
    headers = {"Authorization": f"Bearer {access_token}"} if access_token else {}
    return create_client(
        settings.supabase_url,
        settings.supabase_key,
        options=ClientOptions(
            headers=headers, auto_refresh_token=False, persist_session=False,
            # Email links must carry the session itself: PKCE needs a verifier
            # that would be lost with this one-request client
            flow_type="implicit",
        ),
    )


def get_supabase(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> Client:
    """Per-request client: row-level security applies as the calling user."""
    return new_client(credentials.credentials)


@lru_cache()
def get_admin() -> Client:
    """
    Service-role client that bypasses row-level security. Use only for shared
    paper data and account deletion, and never sign a user in with it.
    """
    return create_client(
        settings.supabase_url,
        settings.supabase_service_role_key,
        options=ClientOptions(auto_refresh_token=False, persist_session=False),
    )
