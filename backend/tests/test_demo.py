"""Demo-mode bootstrap used by the hosted showcase."""
from unittest.mock import MagicMock, patch

from tests.conftest import get_conn


def test_bootstrap_creates_user_ingests_and_grants_access(tmp_path):
    (tmp_path / "a.txt").write_text("1. RENT\nThe rent is RM100.")
    (tmp_path / "ignore.exe").write_text("x")

    from app.services import demo

    service = MagicMock()
    service.list_documents.return_value = []
    with patch.object(demo.settings, "DEMO_MODE", True), \
         patch.object(demo.settings, "DEMO_PASSWORD", "demo-pass"), \
         patch.object(demo.settings, "DEMO_USERNAME", "demo_t"), \
         patch.object(demo.settings, "DEMO_DATA_DIR", str(tmp_path)), \
         patch("app.services.demo.db", new=__import__("tests.conftest", fromlist=["FakeDB"]).FakeDB):
        demo.bootstrap_demo(service)
        info = demo.demo_info()

    service.ingest_file.assert_called_once()
    assert service.ingest_file.call_args.kwargs["filename"] == "a.txt"
    row = get_conn().execute("SELECT role FROM users WHERE username='demo_t'").fetchone()
    assert row["role"] == "staff"
    from app.db.repositories.docs import DocsRepository
    assert "demo_t" in DocsRepository().get_access("a.txt")
    assert info == {"enabled": True, "username": "demo_t", "password": "demo-pass"}


def test_demo_info_disabled_by_default():
    from app.services import demo
    assert demo.demo_info() == {"enabled": False}
