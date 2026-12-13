"""
Backend for the browser tests: the real FastAPI app (auth, Casbin, SQLite, routes)
with the AI pipeline replaced by canned answers, so tests run without Ollama,
Qdrant or model downloads. Evidence excerpts are taken from the real sample
documents in backend/demo_data, so the citation viewer is tested on real text.

    npm run build && python3 e2e/stub_backend.py      # serves http://127.0.0.1:4300
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "backend"))

STATE = tempfile.mkdtemp(prefix="crag-e2e-")
os.environ.update(
    SQLITE_PATH=os.path.join(STATE, "app.db"),
    STATIC_DIR=os.path.join(ROOT, "frontend-angular", "dist", "frontend-angular", "browser"),
    DEMO_MODE="true",
    DEMO_PASSWORD="e2e-demo-pass",
    MASTER_PASSWORD="e2e-master-pass",
    ADMIN_PASSWORD="e2e-admin-pass",
    APP_ENV="development",
)

import app.core.deps as deps  # noqa: E402
from app.services.crag.language import LanguageMixin  # noqa: E402
from app.services.crag.scope import ScopeMixin  # noqa: E402

DEMO_DIR = os.path.join(ROOT, "backend", "demo_data")
LEASE = "SAMPLE_Tenancy_Agreement_Mont_Kiara.txt"


def _read(name: str) -> str:
    with open(os.path.join(DEMO_DIR, name), encoding="utf-8") as fh:
        return fh.read()


def _clause(text: str, start: str) -> str:
    """One clause of the sample lease, reflowed onto one line like a retrieved chunk."""
    at = text.index(start)
    end = text.find("\n", at)
    return " ".join(text[at:end].split())


class StubCRAG(ScopeMixin, LanguageMixin):
    def __init__(self):
        self.docs = {}
        self.vector_service = self

    # documents
    def list_documents(self):
        return sorted(self.docs)

    def ingest_file(self, filename, content):
        self.docs[filename] = content.decode("utf-8", errors="ignore")
        return f"Successfully ingested '{filename}'."

    def delete_document(self, filename):
        return self.docs.pop(filename, None) is not None

    def _load_doc_text(self, filename):
        return self.docs.get(filename, "")

    def get_file_chunks(self, filename, limit=200):
        return []

    # answers
    def build_rag_plan(self, query, **kw):
        language = self.detect_language(query)
        q = query.lower()
        lease = self.docs.get(LEASE) or _read(LEASE)
        evidence = [{
            "file_name": LEASE, "page_label": "doc", "clause": "7.1", "score": 0.91,
            "excerpt": _clause(lease, "7.1 Early termination"),
        }]
        if "penang" in q:
            return {"intent": "DOMAIN", "direct_answer": self.localize_reply(self.KL_SCOPE_MESSAGE, language),
                    "evidence": [], "sources": [], "language": language}
        if "unknown" in q:
            return {"intent": "DOMAIN", "direct_answer": self.localize_reply(self.ADMIN_UPDATE_MESSAGE, language),
                    "evidence": evidence, "sources": [], "language": language}
        answer = (
            "Menurut **Fasal 7.1**, penyewa boleh menamatkan penyewaan selepas 12 bulan pertama dengan notis bertulis **2 bulan**."
            if language == "ms" else
            "Under **Clause 7.1**, the tenant may end the tenancy after the first 12 months by giving:\n\n"
            "- **2 months'** written notice\n- leaving within the first 12 months forfeits the security deposit"
        )
        return {"intent": "DOMAIN", "direct_answer": answer, "evidence": evidence,
                "sources": [f"{LEASE} (Clause 7.1)"], "confidence": 0.88, "language": language}

    def generate_response(self, query, history=None, user_context=None):
        plan = self.build_rag_plan(query)
        return {"answer": plan["direct_answer"], "sources": plan.get("sources", []), "evidence": plan.get("evidence", []),
                "confidence": plan.get("confidence", 0.0), "bleu_score": 0.8, "session_updates": {},
                "language": plan.get("language", "en"), "refused": self.is_refusal(plan["direct_answer"])}

    def suggest_followups(self, question, answer, evidence, language="en", count=3):
        return ["How much is the security deposit?", "Who pays for air-conditioner servicing?"]

    def summarize_document(self, file_name, focus=None, mode="infographic"):
        return {"ok": True, "mode": "summary", "file_name": file_name, "text": "- Two-year tenancy\n- Rent **RM3,500** a month"}

    def _enforce_safe_output(self, text):
        return text

    def _compute_grounding_score(self, *args):
        return 0.82

    def _sanitize_answer_text(self, text):
        return text

    def _detect_task_type(self, *args, **kwargs):
        return "qa"

    def _build_session_state_updates(self, **kwargs):
        return {}


_stub = StubCRAG()
deps.get_crag_service = lambda: _stub

from app.serve import app  # noqa: E402

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("E2E_PORT", "4300")), log_level="warning")
