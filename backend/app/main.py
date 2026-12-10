import json
import logging
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.db.init_db import ensure_schema
from app.db.seed import seed_defaults
from app.api.routes import auth, users, chat, crag, logs, rbac
from app.core.deps import get_crag_service
from app.db.sqlite import init_db_migrations
from app.db.repositories.logs import LogsRepository
from app.db.repositories.tokens import TokensRepository
from app.services.demo import bootstrap_demo, demo_info

logging.basicConfig(level=logging.DEBUG if settings.DEBUG else logging.INFO)
logger = logging.getLogger("crag")


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_schema()
    init_db_migrations()  # idempotent; safe on every start
    seed_defaults()
    TokensRepository().purge_expired()
    service = get_crag_service()  # warm the heavy models once
    try:
        bootstrap_demo(service)
    except Exception as e:  # a failed demo ingest must not take the API down
        logger.error("Demo bootstrap failed: %s", e)
    yield


app = FastAPI(title="CRAG Real Estate API", version="1.1.0", lifespan=lifespan)

# Browsers reject credentialed requests to a wildcard origin, and a wildcard with
# credentials is unsafe anyway: only allow credentials with an explicit allow-list.
_wildcard = "*" in settings.cors_allow_origins
if _wildcard and settings.is_production:
    raise RuntimeError("CORS_ALLOW_ORIGINS='*' is not allowed when APP_ENV=production.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins,
    allow_credentials=not _wildcard,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Catch-all for 500 crashes to log to the system_logs DB before returning a generic error."""
    endpoint = request.url.path
    traceback_str = traceback.format_exc()
    error_msg = str(exc)

    # try to extract username from authorization header
    username = None
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        username = TokensRepository().validate_token(token)

    # try to extract request payload (json only, never passwords)
    request_payload = None
    try:
        body_bytes = await request.body()
        if body_bytes:
            body = json.loads(body_bytes)
            if isinstance(body, dict):
                for secret_key in ("password", "new_password", "old_password"):
                    if secret_key in body:
                        body[secret_key] = "***"
            request_payload = json.dumps(body)
    except Exception:
        pass  # not json or unreadable

    try:
        LogsRepository().log_error(
            level="ERROR",
            endpoint=endpoint,
            username=username,
            request_payload=request_payload,
            error_message=error_msg,
            traceback_str=traceback_str,
        )
    except Exception as db_err:
        logger.error("Failed to write to system logs: %s", db_err)

    return JSONResponse(
        status_code=500,
        content={"detail": "Internal Server Error. The crash has been logged for administrators."},
    )


@app.get("/health", tags=["health"])
def health() -> dict:
    return {"status": "ok"}


@app.get("/demo/info", tags=["health"])
def get_demo_info() -> dict:
    """Public: tells the login page whether to show the demo account."""
    return demo_info()


app.include_router(auth.router, prefix="/auth", tags=["auth"])
app.include_router(users.router, prefix="/users", tags=["users"])
app.include_router(chat.router, prefix="/chat", tags=["chat"])
app.include_router(crag.router, prefix="/crag", tags=["crag"])
app.include_router(logs.router, prefix="/admin/logs", tags=["logs"])
app.include_router(rbac.router, prefix="/admin/rbac", tags=["rbac"])
