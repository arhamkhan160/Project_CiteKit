import requests
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from supabase import AuthError

from app.config import get_settings
from app.db.supabase import new_client, security
from app.schemas import (
    EmailRequest,
    MessageResponse,
    PasswordUpdate,
    RefreshRequest,
    TokenResponse,
    UserLogin,
    UserSignUp,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
settings = get_settings()

# Where links in emails lead. Supabase must allow these addresses (URL
# Configuration > Redirect URLs), or it uses its Site URL instead.
SITE = settings.frontend_url.rstrip("/")
CONFIRMED_URL = f"{SITE}/auth/login"
RESET_URL = f"{SITE}/auth/reset-password"


def _token_response(client, auth_response) -> TokenResponse:
    """Build the login/refresh response. `client` is signed in as the user."""
    user, session = auth_response.user, auth_response.session
    profile = client.table("profiles").select("name").eq("id", user.id).execute()
    return TokenResponse(
        access_token=session.access_token,
        refresh_token=session.refresh_token,
        expires_in=session.expires_in,
        user={
            "id": user.id,
            "email": user.email,
            "name": (profile.data[0]["name"] if profile.data else "") or "",
        },
    )


def _auth_failure(e: AuthError) -> HTTPException:
    """Pass Supabase's user-facing message on, but hide its server errors."""
    code = getattr(e, "status", 400)
    if not code or code >= 500:  # 0 or None: Supabase could not be reached
        return HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Authentication service unavailable"
        )
    if getattr(e, "code", None) == "over_email_send_rate_limit":
        return HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many emails were sent from CiteKit. Try again in an hour.",
        )
    return HTTPException(code, e.message)


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def signup(user_data: UserSignUp):
    """
    Register a new user. A database trigger creates the profile from the
    user metadata.
    """
    try:
        auth_response = new_client().auth.sign_up({
            "email": user_data.email,
            "password": user_data.password,
            "options": {
                "data": {"name": user_data.name},
                "email_redirect_to": CONFIRMED_URL,
            },
        })
    except AuthError as e:
        if e.code in ("user_already_exists", "email_exists"):
            raise HTTPException(
                status.HTTP_409_CONFLICT, "User with this email already exists"
            )
        raise _auth_failure(e)

    if auth_response.user is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Failed to create user account"
        )

    user = {
        "id": auth_response.user.id,
        "email": user_data.email,
        "name": user_data.name,
    }
    session = auth_response.session
    if session is None:
        # Email confirmation is required
        user["message"] = "Please check your email to confirm your account"
        return TokenResponse(access_token="", refresh_token="", expires_in=0, user=user)

    return TokenResponse(
        access_token=session.access_token,
        refresh_token=session.refresh_token,
        expires_in=session.expires_in,
        user=user,
    )


@router.post("/login", response_model=TokenResponse)
def login(credentials: UserLogin):
    """Login with email and password."""
    client = new_client()
    try:
        auth_response = client.auth.sign_in_with_password(
            {"email": credentials.email, "password": credentials.password}
        )
    except AuthError as e:
        if e.code == "email_not_confirmed":
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "Please confirm your email before logging in. "
                "Check your inbox for the confirmation link.",
            )
        if e.code == "invalid_credentials":
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, "Invalid email or password"
            )
        raise _auth_failure(e)
    return _token_response(client, auth_response)


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(data: RefreshRequest):
    """Exchange a refresh token for a new session."""
    client = new_client()
    try:
        auth_response = client.auth.refresh_session(data.refresh_token)
    except AuthError as e:
        failure = _auth_failure(e)
        if failure.status_code in (429, 503):
            raise failure
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    if auth_response.session is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    return _token_response(client, auth_response)


@router.post("/logout", response_model=MessageResponse)
def logout(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """End the caller's current session; their other devices stay signed in."""
    try:
        new_client().auth.admin.sign_out(credentials.credentials, "local")
    except AuthError as e:
        # An expired or already ended session is as logged out as it gets
        if getattr(e, "status", None) not in (401, 403, 404):
            raise _auth_failure(e)
    return MessageResponse(message="Successfully logged out")


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(data: EmailRequest):
    """Send password reset email."""
    try:
        new_client().auth.reset_password_for_email(
            data.email,
            options={"redirect_to": RESET_URL},
        )
    except AuthError as e:
        raise _auth_failure(e)
    return MessageResponse(message="Password reset email sent")


@router.post("/update-password", response_model=MessageResponse)
def update_password(
    data: PasswordUpdate,
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """
    Set a new password with the session from a reset link. Sent as that user,
    so Supabase's own password rules apply.
    """
    try:
        resp = requests.put(
            f"{settings.supabase_url}/auth/v1/user",
            headers={
                "apikey": settings.supabase_key,
                "Authorization": f"Bearer {credentials.credentials}",
            },
            json={"password": data.password},
            timeout=10,
        )
    except requests.RequestException:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Authentication service unavailable"
        )
    if resp.status_code in (401, 403):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "This reset link has expired. Request a new one.",
        )
    if resp.status_code >= 500:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Authentication service unavailable"
        )
    if not resp.ok:
        raise HTTPException(
            resp.status_code, resp.json().get("msg", "Could not update the password")
        )
    return MessageResponse(message="Password updated")


@router.post("/resend-confirmation", response_model=MessageResponse)
def resend_confirmation(data: EmailRequest):
    """Resend email confirmation link."""
    try:
        new_client().auth.resend({
            "type": "signup",
            "email": data.email,
            "options": {"email_redirect_to": CONFIRMED_URL},
        })
    except AuthError as e:
        raise _auth_failure(e)
    return MessageResponse(
        message="Confirmation email sent. Please check your inbox."
    )
