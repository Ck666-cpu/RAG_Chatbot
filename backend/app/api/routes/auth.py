from fastapi import APIRouter, Depends, Header, HTTPException, Request

from app.models.schemas import LoginRequest, AuthResponse
from app.db.repositories.users import UsersRepository
from app.db.repositories.tokens import TokensRepository
from app.db.repositories.login_attempts import LoginAttemptsRepository
from app.core.deps import get_current_user
from app.core.config import settings

router = APIRouter()


def _attempt_keys(request: Request, username: str) -> list[str]:
    # Lock per username only: behind a proxy every login shares one IP, so an
    # IP-based key would let one person lock out all users.
    name = (username or "").strip().lower()
    # The public demo account's password is shown on the login page; locking it
    # would only let a visitor block everyone else from the demo.
    if settings.DEMO_MODE and name == settings.DEMO_USERNAME.lower():
        return []
    return [f"user:{name}"]


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request) -> AuthResponse:
    attempts = LoginAttemptsRepository()
    keys = _attempt_keys(request, payload.username)

    locked_for = max((attempts.seconds_locked(k) for k in keys), default=0)
    if locked_for:
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed login attempts. Try again in {locked_for} seconds.",
            headers={"Retry-After": str(locked_for)},
        )

    users = UsersRepository()
    user = users.authenticate(payload.username, payload.password)
    if not user:
        for k in keys:
            attempts.record_failure(k)
        raise HTTPException(status_code=401, detail="Invalid username or password.")

    for k in keys:
        attempts.reset(k)

    tokens = TokensRepository()
    tokens.purge_expired()
    token = tokens.issue_token(user["username"])
    return AuthResponse(access_token=token, user=user)


@router.post("/logout")
def logout(authorization: str | None = Header(default=None), current=Depends(get_current_user)) -> dict:
    token = (authorization or "").split(" ", 1)[1].strip()
    TokensRepository().revoke_token(token)
    return {"status": "ok"}
