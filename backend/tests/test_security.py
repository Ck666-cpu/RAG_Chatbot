"""
Regression tests for access-control and hardening fixes:

- a user with no assigned documents must not search the whole collection
- file_filter must be checked against the caller's accessible documents
- a session_id belonging to another user must be rejected
- login lockout, logout, and the DEBUG-only crash hook
- answer feedback ownership
"""
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from tests.conftest import get_conn
from tests.test_crag_service import build_service, make_fake_node


# helpers
def _make_user(username: str, role: str = "staff", password: str = "pw-123456") -> str:
    from app.core.security import hash_password
    from app.db.repositories.tokens import TokensRepository

    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO users (username, password_hash, role, name, email, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (username, hash_password(password), role, username.title(), f"{username}@test.com", "2026-01-01"),
    )
    conn.commit()
    return TokensRepository().issue_token(username)


@pytest.fixture()
def fresh_client(app):
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture()
def crag_mock(app):
    """The CRAGService mock the routes receive through Depends(get_crag_service)."""
    from app.api.routes import crag as crag_routes

    mock = crag_routes.get_crag_service()
    mock.reset_mock()
    mock.list_documents.return_value = ["public.pdf", "secret.pdf"]
    mock.ADMIN_UPDATE_MESSAGE = "No relevant information found."
    mock.KL_SCOPE_MESSAGE = "Out of scope."
    return mock


# service-level guards
class TestRetrievalAccessGuards:
    def test_empty_accessible_files_never_searches_everything(self):
        service, _, _ = build_service()
        with patch("app.services.crag.retrieval.VectorIndexRetriever") as Retriever:
            nodes = service._retrieve_nodes("security deposit", accessible_files=[])
        assert nodes == []
        Retriever.assert_not_called()

    def test_file_filter_outside_accessible_files_is_refused(self):
        service, _, _ = build_service()
        with patch("app.services.crag.retrieval.VectorIndexRetriever") as Retriever:
            nodes = service._retrieve_nodes("deposit", file_filter="secret.pdf", accessible_files=["public.pdf"])
        assert nodes == []
        Retriever.assert_not_called()

    def test_build_rag_plan_refuses_unassigned_scope(self):
        service, mock_llm, _ = build_service()
        mock_llm.complete.return_value.text = "DOMAIN"
        plan = service.build_rag_plan(
            "what is the deposit?",
            history=[],
            file_filter="secret.pdf",
            accessible_files=["public.pdf"],
        )
        assert plan["direct_answer"] == service.ADMIN_UPDATE_MESSAGE
        assert plan["evidence"] == []

    def test_accessible_files_are_passed_as_metadata_filter(self):
        service, _, _ = build_service()
        retriever = MagicMock()
        retriever.retrieve.return_value = []
        with patch("app.services.crag.retrieval.VectorIndexRetriever", return_value=retriever) as Retriever:
            service._retrieve_nodes("deposit", accessible_files=["public.pdf"])
        filters = Retriever.call_args.kwargs["filters"]
        assert filters.filters[0].value == ["public.pdf"]


class TestHybridFusion:
    def test_exact_clause_match_is_promoted(self):
        service, _, _ = build_service()
        nodes = [
            make_fake_node("General discussion about the tenancy and the premises.", score=0.9),
            make_fake_node("The landlord maintains the common areas of the building.", score=0.8),
            make_fake_node("Clause 7.1 The tenant shall give two months notice.", score=0.1),
        ]
        fused = service._hybrid_fuse("what does clause 7.1 say", nodes)
        assert fused[0].get_content().startswith("Clause 7.1")

    def test_no_lexical_signal_keeps_dense_order(self):
        service, _, _ = build_service()
        nodes = [make_fake_node("alpha beta", 0.9), make_fake_node("gamma delta", 0.5)]
        assert service._hybrid_fuse("zzz", nodes) == nodes


# route-level guards
class TestQueryRouteAccess:
    def test_staff_cannot_scope_to_unassigned_document(self, fresh_client, crag_mock):
        token = _make_user("staff_scope")
        r = fresh_client.post(
            "/crag/query",
            json={"question": "summarize", "file_filter": "secret.pdf"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 403
        crag_mock.generate_response.assert_not_called()

    def test_stream_rejects_unassigned_document(self, fresh_client, crag_mock):
        token = _make_user("staff_scope_stream")
        r = fresh_client.post(
            "/crag/query_stream",
            json={"question": "summarize", "file_filter": "secret.pdf"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 403
        crag_mock.build_rag_plan.assert_not_called()

    def test_cannot_use_another_users_session(self, fresh_client, crag_mock):
        from app.db.repositories.chat import ChatRepository

        victim_session = ChatRepository().create_session("victim_user", "private question")
        token = _make_user("attacker_user")
        for path in ("/crag/query", "/crag/query_stream"):
            r = fresh_client.post(
                path,
                json={"question": "what did I ask before?", "session_id": victim_session.id},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert r.status_code == 404, path
        crag_mock.generate_response.assert_not_called()
        crag_mock.build_rag_plan.assert_not_called()

    def test_crash_hook_disabled_without_debug(self, fresh_client, crag_mock):
        token = _make_user("crash_user")
        crag_mock.generate_response.return_value = {"answer": "ok", "sources": [], "evidence": []}
        r = fresh_client.post(
            "/crag/query",
            json={"question": "CRASH_TEST"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 200


class TestAuthHardening:
    def test_lockout_after_repeated_failures(self, fresh_client):
        from app.core.config import settings
        from app.db.repositories.login_attempts import LoginAttemptsRepository

        # earlier tests share the TestClient IP; start from a clean slate
        LoginAttemptsRepository().reset("user:lockme")
        LoginAttemptsRepository().reset("ip:testclient")
        _make_user("lockme", password="correct-password")
        for _ in range(settings.LOGIN_MAX_ATTEMPTS):
            r = fresh_client.post("/auth/login", json={"username": "lockme", "password": "wrong"})
            assert r.status_code == 401
        r = fresh_client.post("/auth/login", json={"username": "lockme", "password": "correct-password"})
        assert r.status_code == 429
        assert "Retry-After" in r.headers

        # clean up so other tests using the same client IP are not locked out
        from app.db.repositories.login_attempts import LoginAttemptsRepository
        LoginAttemptsRepository().reset("user:lockme")
        LoginAttemptsRepository().reset("ip:testclient")

    def test_logout_revokes_token(self, fresh_client):
        token = _make_user("logout_user")
        headers = {"Authorization": f"Bearer {token}"}
        assert fresh_client.post("/auth/logout", headers=headers).status_code == 200
        assert fresh_client.get("/chat/sessions", headers=headers).status_code == 401


class TestFeedback:
    def test_feedback_on_own_answer_and_not_others(self, fresh_client):
        from app.db.repositories.chat import ChatRepository

        repo = ChatRepository()
        own = repo.create_session("fb_owner", "q")
        msg = repo.append_message(own.id, {"role": "assistant", "content": "answer"})
        other = repo.create_session("fb_other", "q")
        other_msg = repo.append_message(other.id, {"role": "assistant", "content": "answer"})

        token = _make_user("fb_owner")
        headers = {"Authorization": f"Bearer {token}"}

        r = fresh_client.post(f"/chat/messages/{msg['id']}/feedback", json={"rating": 1}, headers=headers)
        assert r.status_code == 200
        r = fresh_client.post(f"/chat/messages/{other_msg['id']}/feedback", json={"rating": -1}, headers=headers)
        assert r.status_code == 404

        messages = fresh_client.get(f"/chat/sessions/{own.id}/messages", headers=headers).json()
        assert messages[-1]["feedback"] == 1
        assert messages[-1]["id"] == msg["id"]

    def test_invalid_rating_rejected(self, fresh_client):
        token = _make_user("fb_invalid")
        r = fresh_client.post(
            "/chat/messages/1/feedback", json={"rating": 5}, headers={"Authorization": f"Bearer {token}"}
        )
        assert r.status_code == 422


class TestCasbinRouteTemplates:
    """Casbin must see the full prefixed template, whatever the FastAPI version."""

    def test_route_template_includes_router_prefix(self):
        from fastapi import APIRouter, FastAPI, Request
        from app.core.deps import route_template

        router = APIRouter()

        @router.get("/documents/{filename}/access")
        def _access(filename: str, request: Request):
            return route_template(request)

        @router.get("/documents/my")
        def _mine(request: Request):
            return route_template(request)

        app = FastAPI()
        app.include_router(router, prefix="/crag")
        client = TestClient(app)
        assert client.get("/crag/documents/my").json() == "/crag/documents/my"
        assert client.get("/crag/documents/a%20b.pdf/access").json() == "/crag/documents/{filename}/access"

    def test_real_policy_allows_staff_chat_and_denies_admin_routes(self):
        import casbin, os
        import app.core.security_casbin as sc

        base = os.path.dirname(sc.__file__)
        e = casbin.Enforcer(os.path.join(base, "rbac_model.conf"), os.path.join(base, "policy.csv"))
        assert e.enforce("staff", "/crag/query_stream", "POST")
        assert e.enforce("staff", "/chat/messages/{message_id}/feedback", "POST")
        assert e.enforce("admin", "/crag/documents/{filename}/access", "PUT")
        assert not e.enforce("staff", "/crag/documents", "GET")
        assert not e.enforce("staff", "/crag/ingest", "POST")
        assert not e.enforce("admin", "/admin/logs", "GET")

    def test_route_template_strips_mount_prefix(self):
        from fastapi import APIRouter, FastAPI, Request
        from app.core.deps import route_template

        router = APIRouter()

        @router.get("/documents/{filename}/access")
        def _access(filename: str, request: Request):
            return route_template(request)

        api = FastAPI()
        api.include_router(router, prefix="/crag")
        root = FastAPI()
        root.mount("/api", api)
        client = TestClient(root)
        assert client.get("/api/crag/documents/x.pdf/access").json() == "/crag/documents/{filename}/access"


def test_demo_account_is_never_locked(app):
    from app.api.routes import auth as auth_routes
    from tests.test_security import _make_user

    client = TestClient(app, raise_server_exceptions=False)
    _make_user("demo_pub", password="demo-public-pass")
    with patch.object(auth_routes.settings, "DEMO_MODE", True), \
         patch.object(auth_routes.settings, "DEMO_USERNAME", "demo_pub"):
        for _ in range(8):
            assert client.post("/auth/login", json={"username": "demo_pub", "password": "nope"}).status_code == 401
        r = client.post("/auth/login", json={"username": "demo_pub", "password": "demo-public-pass"})
    assert r.status_code == 200
