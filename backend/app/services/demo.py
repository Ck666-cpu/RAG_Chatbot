"""
Showcase bootstrap (DEMO_MODE=true).

Hosted demos such as a Hugging Face Space start from an empty disk on every
restart, so on startup we:
  1. create a staff account (DEMO_USERNAME / DEMO_PASSWORD) if it does not exist,
  2. ingest the sample documents from DEMO_DATA_DIR when the collection is empty,
  3. give the demo account access to those documents.
"""
import logging
import os
from datetime import datetime

from app.core.config import settings
from app.core.security import hash_password
from app.db.repositories.docs import DocsRepository
from app.db.sqlite import db

logger = logging.getLogger("crag.demo")

DEMO_EXTENSIONS = {".txt", ".pdf", ".docx", ".md"}


def ensure_demo_user() -> None:
    if not settings.DEMO_PASSWORD:
        logger.warning("DEMO_MODE is on but DEMO_PASSWORD is empty; no demo account created.")
        return
    with db() as conn:
        exists = conn.execute("SELECT 1 FROM users WHERE username=?", (settings.DEMO_USERNAME,)).fetchone()
        if exists:
            return
        conn.execute(
            "INSERT INTO users (username,password_hash,role,name,email,created_at,last_login) VALUES (?,?,?,?,?,?,?)",
            (
                settings.DEMO_USERNAME,
                hash_password(settings.DEMO_PASSWORD),
                "staff",
                "Demo User",
                "demo@example.com",
                datetime.now().strftime("%Y-%m-%d"),
                None,
            ),
        )
    logger.info("Created demo staff account '%s'.", settings.DEMO_USERNAME)


def demo_files() -> list[str]:
    folder = settings.DEMO_DATA_DIR
    if not os.path.isdir(folder):
        return []
    return sorted(
        os.path.join(folder, f)
        for f in os.listdir(folder)
        if os.path.splitext(f)[1].lower() in DEMO_EXTENSIONS
    )


def bootstrap_demo(service) -> None:
    if not settings.DEMO_MODE:
        return
    ensure_demo_user()

    files = demo_files()
    if not files:
        logger.warning("DEMO_MODE is on but no sample documents were found in %s.", settings.DEMO_DATA_DIR)
        return

    existing = set(service.list_documents())
    docs_repo = DocsRepository()
    for path in files:
        name = os.path.basename(path)
        if name not in existing:
            logger.info("Ingesting demo document %s", name)
            with open(path, "rb") as fh:
                service.ingest_file(filename=name, content=fh.read())
        if settings.DEMO_PASSWORD:
            current = docs_repo.get_access(name)
            if settings.DEMO_USERNAME not in current:
                docs_repo.set_access(name, current + [settings.DEMO_USERNAME])


def demo_info() -> dict:
    info = {"enabled": settings.DEMO_MODE and bool(settings.DEMO_PASSWORD)}
    if info["enabled"] and settings.DEMO_SHOW_CREDENTIALS:
        info.update({"username": settings.DEMO_USERNAME, "password": settings.DEMO_PASSWORD})
    return info
