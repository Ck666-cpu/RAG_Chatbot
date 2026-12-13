"""Malay / Chinese questions and suggested follow-up questions."""
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.services.crag.language import detect_language
from tests.test_crag_service import build_service, make_fake_node


class TestLanguageDetection:
    @pytest.mark.parametrize("text,expected", [
        ("What is the notice period for early termination?", "en"),
        ("Which LRT station is nearest to Bangsar South?", "en"),
        ("Is there a mall near Mont Kiara?", "en"),
        ("Berapa tempoh notis untuk penamatan awal?", "ms"),
        ("Adakah tuan rumah perlu bayar cukai pintu?", "ms"),
        ("Berapa deposit?", "ms"),
        ("提前终止租约需要多久通知？", "zh"),
        ("你好", "zh"),
        ("", "en"),
    ])
    def test_detect(self, text, expected):
        assert detect_language(text) == expected


class TestMultilingualPlan:
    def test_malay_question_is_searched_in_english_and_answered_in_malay(self):
        service, mock_llm, _ = build_service()
        mock_llm.complete.return_value.text = "What is the notice period for early termination of the tenancy?"
        node = make_fake_node(
            "7.1 Early termination by the Tenant: the Tenant may end the tenancy after the first twelve "
            "months by giving two months written notice period for termination.", score=5.0)
        retriever = MagicMock()
        retriever.retrieve.return_value = [node]
        with patch("app.services.crag.retrieval.VectorIndexRetriever", return_value=retriever):
            plan = service.build_rag_plan("Berapa tempoh notis untuk penamatan awal sewa?", history=[])

        assert plan["language"] == "ms"
        # retrieval ran on the English translation, not the Malay text
        assert "notice period" in retriever.retrieve.call_args.args[0]
        assert plan.get("prompt"), plan
        assert "Bahasa Melayu" in plan["prompt"]
        assert plan["prompt"].index("Bahasa Melayu") < plan["prompt"].index("<|assistant|>")

    def test_malay_question_about_penang_gets_malay_scope_reply(self):
        service, mock_llm, _ = build_service()
        mock_llm.complete.return_value.text = "How much is the house rent in Penang?"
        plan = service.build_rag_plan("Berapa sewa rumah di Penang?", history=[])
        assert plan["direct_answer"].startswith("Chatbot ini hanya menjawab soalan tentang Kuala Lumpur")
        assert service.is_refusal(plan["direct_answer"])

    def test_chinese_greeting_is_localised(self):
        service, mock_llm, _ = build_service()
        mock_llm.complete.return_value.text = "Hello"
        plan = service.build_rag_plan("你好", history=[])
        assert plan["intent"] == "GREETING"
        assert plan["direct_answer"].startswith("你好！")

    def test_failed_translation_falls_back_to_original_text(self):
        service, mock_llm, _ = build_service()
        mock_llm.complete.side_effect = RuntimeError("ollama down")
        assert service._translate_to_english("Berapa deposit?", "ms") == "Berapa deposit?"

    def test_chinese_text_survives_the_output_filter(self):
        service, _, _ = build_service()
        text = "根据第7.1条，提前终止需要提前两个月书面通知。"
        assert service._enforce_safe_output(text) == text

    def test_english_refusal_is_localised(self):
        service, _, _ = build_service()
        assert service.localize_reply(service.ADMIN_UPDATE_MESSAGE, "zh") == "未找到相关信息。请联系管理员更新文档数据库。"
        assert service.localize_reply("Some answer", "ms") == "Some answer"
        assert service.localize_reply(service.ADMIN_UPDATE_MESSAGE, "en") == service.ADMIN_UPDATE_MESSAGE


EVIDENCE = [{
    "file_name": "lease.txt", "page_label": "doc", "score": 0.9,
    "excerpt": "3.1 Security deposit: RM7,000. 3.2 Utility deposit: RM1,750. Deposits are refundable within fourteen days.",
}]


class TestFollowups:
    def test_cleans_numbering_duplicates_and_unanswerable_questions(self):
        service, mock_llm, _ = build_service()
        mock_llm.complete.return_value.text = (
            "1. When is the security deposit refunded?\n"
            "2) How much is the utility deposit\n"
            "- What is the notice period for early termination?\n"     # same as the question asked
            "What is the best restaurant in Bukit Bintang?\n"          # not in the excerpts
            "Is the deposit refundable?\n"
        )
        out = service.suggest_followups("What is the notice period for early termination?", "Two months.", EVIDENCE)
        assert out == ["When is the security deposit refunded?", "How much is the utility deposit?", "Is the deposit refundable?"]

    def test_no_suggestions_for_refusals_or_without_evidence(self):
        service, mock_llm, _ = build_service()
        assert service.suggest_followups("q", service.ADMIN_UPDATE_MESSAGE, EVIDENCE) == []
        assert service.suggest_followups("q", "answer", []) == []
        mock_llm.complete.assert_not_called()


class TestFollowupsRoute:
    def test_only_for_own_answers(self, app):
        from app.db.repositories.chat import ChatRepository
        from app.api.routes import crag as crag_routes
        from tests.test_security import _make_user

        repo = ChatRepository()
        own = repo.create_session("fu_owner", "deposit?")
        repo.append_message(own.id, {"role": "user", "content": "How much is the deposit?"})
        msg = repo.append_message(own.id, {"role": "assistant", "content": "RM7,000.", "evidence": EVIDENCE})
        other = repo.create_session("fu_other", "x")
        other_msg = repo.append_message(other.id, {"role": "assistant", "content": "x"})

        service = crag_routes.get_crag_service()
        service.reset_mock()
        service.detect_language.return_value = "en"
        service.suggest_followups.return_value = ["When is the deposit refunded?"]

        client = TestClient(app, raise_server_exceptions=False)
        headers = {"Authorization": f"Bearer {_make_user('fu_owner')}"}
        r = client.post("/crag/followups", json={"message_id": msg["id"]}, headers=headers)
        assert r.status_code == 200
        assert r.json() == {"suggestions": ["When is the deposit refunded?"]}
        args = service.suggest_followups.call_args.args
        assert args[0] == "How much is the deposit?" and args[1] == "RM7,000." and args[2] == EVIDENCE

        r = client.post("/crag/followups", json={"message_id": other_msg["id"]}, headers=headers)
        assert r.status_code == 404


class TestDocumentTextRoute:
    def test_text_only_for_accessible_documents(self, app):
        from app.api.routes import crag as crag_routes
        from app.db.repositories.docs import DocsRepository
        from tests.test_security import _make_user

        service = crag_routes.get_crag_service()
        service.reset_mock()
        service.list_documents.return_value = ["lease.txt", "secret.txt"]
        service._load_doc_text.return_value = "1. RENT\nThe rent is RM3,500."
        DocsRepository().set_access("lease.txt", ["doc_reader"])

        client = TestClient(app, raise_server_exceptions=False)
        headers = {"Authorization": f"Bearer {_make_user('doc_reader')}"}
        r = client.get("/crag/documents/lease.txt/text", headers=headers)
        assert r.status_code == 200
        assert r.json()["text"].startswith("1. RENT")
        assert client.get("/crag/documents/secret.txt/text", headers=headers).status_code == 404
