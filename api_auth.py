"""
Optional login for the API.

Login is ON only when the API_PASSWORD environment variable is set.
  API_USERNAME     default: admin
  API_PASSWORD     no default; leave unset to disable login
  API_TOKEN_HOURS  default: 12
"""
import base64
import hashlib
import hmac
import os
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

API_USERNAME = os.getenv("API_USERNAME", "admin")
API_PASSWORD = os.getenv("API_PASSWORD", "")
TOKEN_SECONDS = int(float(os.getenv("API_TOKEN_HOURS", "12")) * 3600)

# New on every start, so restarting the backend logs everyone out.
_SECRET = secrets.token_bytes(32)

_bearer = HTTPBearer(auto_error=False)
router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    token: str
    token_type: str
    expires_in: int


def auth_enabled() -> bool:
    return bool(API_PASSWORD)


def _sign(payload: str) -> str:
    return hmac.new(_SECRET, payload.encode(), hashlib.sha256).hexdigest()


def _create_token() -> str:
    expires = int(time.time()) + TOKEN_SECONDS
    payload = base64.urlsafe_b64encode(str(expires).encode()).decode()
    return f"{payload}.{_sign(payload)}"


def _token_is_valid(token: str) -> bool:
    try:
        payload, signature = token.split(".", 1)
        if not hmac.compare_digest(signature.encode(), _sign(payload).encode()):
            return False
        return int(base64.urlsafe_b64decode(payload.encode())) > time.time()
    except ValueError:
        return False


def require_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> None:
    """Dependency for protected endpoints. Does nothing when login is disabled."""
    if not auth_enabled():
        return
    if credentials is None or not _token_is_valid(credentials.credentials):
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )


def require_auth_or_query(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    access_token: str | None = Query(default=None),
) -> None:
    """Like require_auth, but the token may also be in ?access_token=...
    Only for the audio endpoint: an <audio> tag cannot send headers."""
    if not auth_enabled():
        return
    token = credentials.credentials if credentials else access_token
    if not token or not _token_is_valid(token):
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )


@router.post("/api/login", response_model=LoginResponse)
def api_login(body: LoginRequest):
    if not auth_enabled():
        raise HTTPException(status_code=400, detail="Login is not enabled on this server")
    user_ok = hmac.compare_digest(body.username.encode(), API_USERNAME.encode())
    password_ok = hmac.compare_digest(body.password.encode(), API_PASSWORD.encode())
    if not (user_ok and password_ok):
        time.sleep(1)  # slows down password guessing
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return LoginResponse(token=_create_token(), token_type="bearer", expires_in=TOKEN_SECONDS)
