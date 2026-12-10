import re
from fastapi import Header, HTTPException, Request, Depends
from app.core.security_casbin import enforcer

from app.db.repositories.tokens import TokensRepository
from app.db.repositories.users import UsersRepository
from functools import lru_cache

# --- service singletons (cached dependencies) ---
# cragservice is heavy (loads embedding model, reranker, vector index, etc.).
# caching it prevents re-initializing on every request.
@lru_cache(maxsize=1)
def get_crag_service():
    # local import avoids any potential import cycles during app startup.
    from app.services.crag_service import CRAGService
    return CRAGService()

def get_current_user(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token.")
    token = authorization.split(" ", 1)[1].strip()

    tokens = TokensRepository()
    username = tokens.validate_token(token)
    if not username:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")

    user = UsersRepository().get_user(username)
    if not user:
        raise HTTPException(status_code=401, detail="User no longer exists.")
    return user


def require_role(current_user: dict, allowed: set[str]) -> None:
    if current_user.get("role") not in allowed:
        raise HTTPException(status_code=403, detail="Forbidden.")

from fastapi import Header, HTTPException, Request, Depends, BackgroundTasks
from app.core.security_casbin import enforcer
from app.db.repositories.rbac import RBACRepository

def route_template(request: Request) -> str:
    """
    Full path template of the matched route, including router prefixes,
    e.g. "/crag/documents/{filename}".

    Older FastAPI versions store the prefixed path on scope["route"].path; newer
    ones (0.12x+) store it relative to the router ("/documents/{filename}"). We
    rebuild the prefix from the concrete request path so both work.
    """
    path = request.url.path
    # when the API is mounted under a prefix (e.g. /api in app.serve), policies are
    # still written without it
    root_path = request.scope.get("root_path") or ""
    if root_path and path.startswith(root_path):
        path = path[len(root_path):] or "/"
    route = request.scope.get("route")
    template = getattr(route, "path", None)
    if not template:
        return path
    if template == path:
        return template

    params = request.path_params or {}
    try:
        concrete = re.sub(r"\{(\w+)(?::\w+)?\}", lambda m: str(params[m.group(1)]), template)
    except KeyError:
        return path

    if path.endswith(concrete):
        return path[: len(path) - len(concrete)] + template
    return path


def check_permission(request: Request, background_tasks: BackgroundTasks, current_user: dict = Depends(get_current_user)) -> None:
    role = current_user.get("role", "user")
    username = current_user.get("username", "unknown")
    
    # path template matching the policy (e.g. /users/{username}), falling back to the raw path
    obj = route_template(request)
    act = request.method
    
    is_allowed = enforcer.enforce(role, obj, act)
    
    # log the decision in the background so it doesn't slow down the request
    repo = RBACRepository()
    action_str = "ALLOWED" if is_allowed else "DENIED"
    background_tasks.add_task(repo.log_access, username, role, obj, act, action_str)

    if not is_allowed:
        raise HTTPException(status_code=403, detail="Forbidden by Casbin.")
