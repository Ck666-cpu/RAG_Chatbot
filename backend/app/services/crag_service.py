"""
CRAGService: the Corrective RAG pipeline.

This module holds the orchestration (set-up, build_rag_plan, generate_response).
The steps live in app/services/crag/:
  scope.py          what is in scope (Kuala Lumpur), greetings, names
  classifier.py     intent and task-type detection
  rewriter.py       follow-up rewriting and the corrective retry
  retrieval.py      access-filtered hybrid retrieval and reranking
  document_scope.py answering from one selected document
  answerability.py  the answerability check and grounding score
  generation.py     answer style and output safety filter
  documents.py      ingestion, stored texts, summaries
  language.py       Malay / Chinese questions over English documents
  followups.py      suggested follow-up questions
"""
from typing import List, Dict, Any, Optional
from llama_index.llms.ollama import Ollama
from llama_index.core import Settings as LlamaSettings, PromptTemplate
from llama_index.core.postprocessor import SentenceTransformerRerank
from app.core.config import settings
from app.services.vector_store import VectorService
from app.services.chart_service import ChartService

from app.services.crag.scope import ScopeMixin
from app.services.crag.classifier import ClassifierMixin
from app.services.crag.rewriter import RewriterMixin
from app.services.crag.retrieval import RetrievalMixin
from app.services.crag.document_scope import DocumentScopeMixin
from app.services.crag.answerability import AnswerabilityMixin
from app.services.crag.generation import GenerationMixin
from app.services.crag.documents import DocumentsMixin
from app.services.crag.followups import FollowupsMixin
from app.services.crag.language import LanguageMixin


class CRAGService(
    ScopeMixin,
    ClassifierMixin,
    RewriterMixin,
    RetrievalMixin,
    DocumentScopeMixin,
    AnswerabilityMixin,
    GenerationMixin,
    DocumentsMixin,
    LanguageMixin,
    FollowupsMixin,
):
    def __init__(self):
        print(f" [CRAG] Initializing with Model: {settings.LLM_MODEL}...")

        self.llm = Ollama(
            model=settings.LLM_MODEL,
            base_url=settings.OLLAMA_BASE_URL,
            request_timeout=300.0,
            temperature=0.1,
            additional_kwargs={
                "num_ctx": settings.LLM_NUM_CTX,
                "num_predict": 1000,
                "stop": [
                    "<|end|>",
                    "<|user|>",
                    "<|assistant|>",
                    "---------------------",
                ],
            },
        )
        LlamaSettings.llm = self.llm

        self.vector_service = VectorService()
        self.index = self.vector_service.get_index()
        self.reranker = SentenceTransformerRerank(model=settings.RERANKER_MODEL, top_n=settings.RERANK_TOP_N)
        self.chart_service = ChartService()

        self.classify_prompt = PromptTemplate(
            "Classify the User Input into exactly one category:\n"
            "1. GREETING: (Hello, Hi, Thanks, Bye)\n"
            "2. SESSION: (User name, preferences)\n"
            "3. GENERAL: (Greeting, chatbot usage, scope questions only)\n"
            "4. DOMAIN: (anything about Kuala Lumpur: real estate, property, tenancy, rent, valuation, financing, neighbourhoods, transport, schools, hospitals, malls, amenities, landmarks, local services)\n"
            "5. DEPENDENT: (Ambiguous follow-ups)\n\n"
            "Examples:\n"
            "User: 'Hi there' -> GREETING\n"
            "User: 'My name is John' -> SESSION\n"
            "User: 'What can you help with?' -> GENERAL\n"
            "User: 'What is the booking fee?' -> DOMAIN\n"
            "User: 'Which LRT station is nearest to Bangsar South?' -> DOMAIN\n"
            "User: 'How much is it?' -> DEPENDENT\n\n"
            "User Input: {query_str}\n"
            "Answer ONLY with the Category Name."
        )

        self.session_prompt = PromptTemplate(
            "User Input: {query_str}\n"
            "Extract the name they want to be called. If none, output NONE.\n"
            "Answer with ONLY the name or NONE.\n"
            "Name:"
        )

        self.multiquery_prompt = PromptTemplate(
            "Rewrite the user's follow-up question into a standalone search query for retrieval.\n"
            "Use the latest concrete topic from the conversation and session memory.\n"
            "Preserve important entities, clauses, names, amounts, and dates when relevant.\n"
            "If the follow-up asks to elaborate, explain more, continue, or clarify, keep the same topic but expand it.\n"
            "If the follow-up cannot be resolved, output ONLY: NONE\n\n"
            "Session memory:\n{session_str}\n\n"
            "Conversation:\n{history_str}\n\n"
            "Follow-up:\n{query_str}\n\n"
            "Output ONLY the rewritten standalone question or NONE."
        )

        self.qa_prompt_tmpl = (
            "<|user|>\n"
            "ROLE: You are a document-grounded assistant for Kuala Lumpur matters (property, tenancy, neighbourhoods, transport, amenities, local services).\n"
            "TASK: Answer the user's question using ONLY the Context.\n\n"
            "HARD RULES:\n"
            "1) Use ONLY facts found in Context. No outside knowledge.\n"
            f"2) If Context does not contain exact or clearly relevant information, reply exactly: \"{self.ADMIN_UPDATE_MESSAGE}\"\n"
            "3) Do NOT infer, guess, generalize, or add external explanations.\n"
            "4) If topic keywords are missing from Context, reply exactly with the fallback message.\n"
            "5) Ignore irrelevant text in Context.\n"
            "6) Do NOT end with a question.\n\n"
            "FORMAT & STYLE INSTRUCTIONS:\n"
            "{style_instruction}\n\n"
            "---------------------\n"
            "Context:\n"
            "{context_str}\n"
            "---------------------\n"
            "Question: {query_str}\n"
            "<|end|>\n"
            "<|assistant|>\n"
        )
        self.qa_prompt = PromptTemplate(self.qa_prompt_tmpl)

        self.corrective_rewrite_prompt = PromptTemplate(
            "A search over Kuala Lumpur documents (tenancy agreements, sale and purchase agreements, "
            "policies, neighbourhood and transport guides) found nothing relevant for the question below.\n"
            "Rewrite it ONCE as a better search query: expand abbreviations, use the formal legal "
            "wording a contract would use (e.g. 'deposit' -> 'security deposit', 'kick out' -> "
            "'termination', 'fix' -> 'repair and maintenance'), and keep every name, amount and date.\n"
            "Do NOT answer the question. Output ONLY the rewritten query on one line.\n\n"
            "Question: {query_str}\n"
            "Rewritten query:"
        )

    # public api
    def generate_response(
        self,
        query: str,
        history: Optional[List[str]] = None,
        user_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        history = history or []
        user_context = user_context or {}

        normalized_query = self._normalize_query(query)
        file_filter = user_context.get("file_filter")
        accessible_files = user_context.get("accessible_files")

        plan = self.build_rag_plan(
            query=normalized_query,
            history=history,
            session_state=user_context.get("session_state") or {},
            file_filter=file_filter,
            accessible_files=accessible_files,
        )

        answer = plan.get("direct_answer")
        if answer is None:
            prompt = plan.get("prompt", normalized_query)
            try:
                answer = self._enforce_safe_output(self.llm.complete(prompt).text.strip())
            except Exception:
                answer = self.ADMIN_UPDATE_MESSAGE
        else:
            answer = self._enforce_safe_output(answer)

        language = plan.get("language", "en")
        refused = self.is_refusal(answer)
        answer = self.localize_reply(answer, language)

        result = {
            "answer": answer,
            "language": language,
            "refused": refused,
            "sources": plan.get("sources", []) if not refused else [],
            "evidence": plan.get("evidence", []) if not refused else [],
            "intent": plan.get("intent", "DOMAIN"),
            "session_updates": dict(plan.get("session_updates") or {}),
            "chart_data": None,
            "confidence": float(plan.get("confidence", 0.0) or 0.0),
            "bleu_score": float(plan.get("bleu_score", 0.0) or 0.0),
        }

        if result["intent"] == "SESSION":
            extracted_name = self._extract_name(normalized_query)
            if extracted_name:
                result["session_updates"] = {"user_name": extracted_name}

        if not refused:
            result["session_updates"].update(
                self._build_session_state_updates(
                    raw_query=normalized_query,
                    resolved_query=plan.get("resolved_query") or normalized_query,
                    answer_text=answer,
                    task_type=self._detect_task_type(plan.get("resolved_query") or normalized_query, file_filter=file_filter),
                    file_filter=file_filter,
                    evidence=result.get("evidence", []),
                )
            )
            try:
                result["chart_data"] = self.chart_service.extract_chart_data(answer, normalized_query)
            except Exception:
                result["chart_data"] = None

        return result

    # streaming plan builder
    def build_rag_plan(
        self,
        query: str,
        history: List[str],
        session_state: Optional[dict] = None,
        file_filter: Optional[str] = None,
        accessible_files: Optional[List[str]] = None,
    ) -> dict:
        """
        Plans the answer: either a direct reply or a grounded prompt for the LLM.

        Malay and Chinese questions are translated to English first, because the
        documents, scope rules and answerability checks are English; the prompt then
        asks for the answer in the user's language, and fixed replies are localised.
        """
        language = self.detect_language(query)
        english_query = query
        if language != "en":
            english_query = self._translate_to_english(self._normalize_query(query), language)
            print(f" [CRAG] Language: {language} | translated: {english_query!r}")

        plan = self._build_rag_plan_en(
            english_query,
            history,
            session_state=session_state,
            file_filter=file_filter,
            accessible_files=accessible_files,
        )
        plan["language"] = language
        if language != "en":
            if plan.get("direct_answer") is not None:
                plan["direct_answer"] = self.localize_reply(plan["direct_answer"], language)
            elif plan.get("prompt"):
                plan["prompt"] = self.add_language_instruction(plan["prompt"], language)
        return plan

    def _build_rag_plan_en(
        self,
        query: str,
        history: List[str],
        session_state: Optional[dict] = None,
        file_filter: Optional[str] = None,
        accessible_files: Optional[List[str]] = None,
    ) -> dict:
        q = self._normalize_query(query)
        history = history or []
        session_state = session_state or {}
        user_name = (session_state.get("user_name") or "").strip()
        task = self._detect_task_type(q, file_filter=file_filter)
        resolved_query = q
        resolved_task = task

        intent = self._classify_input(q)
        if intent == "GENERAL" and (
            task in {"doc_summary", "search", "qa", "comparison", "guidance"} or self._looks_domain_related(q)
        ):
            intent = "DOMAIN"
        if file_filter and task in {"doc_summary", "qa", "search", "comparison"}:
            intent = "DOMAIN"

        print(f" [CRAG] (plan) Intent: {intent} | Query: '{q}' | Task: {task}")

        # scope: questions about places outside Kuala Lumpur are refused up front
        if intent in {"DOMAIN", "DEPENDENT", "GENERAL"} and not file_filter and self._is_out_of_kl_scope(q):
            return self._direct_plan("DOMAIN", self.KL_SCOPE_MESSAGE, confidence=0.0)

        # SECURITY (defence in depth; routes also check): never scope to a document
        # the caller is not allowed to read.
        if file_filter and accessible_files is not None and file_filter not in accessible_files:
            return self._direct_plan("DOMAIN", self.ADMIN_UPDATE_MESSAGE, confidence=0.0)

        if intent == "GREETING":
            return {
                "intent": "GREETING",
                "direct_answer": self._static_greeting_reply(q),
                "sources": [],
                "confidence": 0.95,
                "chart_data": None,
            }

        if intent == "SESSION":
            return {
                "intent": "SESSION",
                "direct_answer": self._safe_session_acknowledgement(q, user_name=user_name),
                "sources": [],
                "confidence": 0.85,
                "chart_data": None,
            }

        if intent == "GENERAL" and not file_filter:
            general_reply = self._safe_general_reply(q)
            return {
                "intent": "GENERAL",
                "direct_answer": general_reply,
                "sources": [],
                "confidence": 0.9 if general_reply != self.ADMIN_UPDATE_MESSAGE else 0.0,
                "chart_data": None,
            }

        if intent == "DEPENDENT":
            resolved_query = self._rewrite_dependent_query(
                q,
                history,
                session_state=session_state,
                file_filter=file_filter,
            )
            if resolved_query == self.ADMIN_UPDATE_MESSAGE and file_filter:
                resolved_query = self._rewrite_scoped_query(q, history, file_filter, session_state=session_state)
            elif resolved_query == self.ADMIN_UPDATE_MESSAGE:
                return self._direct_plan("DOMAIN", self.ADMIN_UPDATE_MESSAGE, confidence=0.0)

            resolved_task = "followup"

        scoped_prompt = None

        if file_filter:
            if self._is_generic_scoped_prompt(resolved_query) or self._is_followup_marker(resolved_query):
                resolved_query = self._rewrite_scoped_query(
                    resolved_query,
                    history,
                    file_filter,
                    session_state=session_state,
                )

            scoped_prompt = self._build_doc_scope_prompt(
                q,
                file_filter,
                resolved_query=resolved_query,
                history=history,
                session_state=session_state,
            )

        if scoped_prompt is not None:
            scoped_prompt["intent"] = "DOMAIN"
            scoped_prompt["resolved_query"] = resolved_query
            scoped_prompt["session_updates"] = self._build_session_state_updates(
                raw_query=q,
                resolved_query=resolved_query,
                answer_text=None,
                task_type=self._detect_task_type(resolved_query, file_filter=file_filter),
                file_filter=file_filter,
                evidence=scoped_prompt.get("evidence", []),
            )
            return scoped_prompt

        ctx = self._retrieve_context(
            resolved_query,
            original_query=resolved_query,
            file_filter=file_filter,
            accessible_files=accessible_files,
        )

        assessment = self._assess_answerability(
            query=resolved_query,
            task_type=resolved_task,
            context=ctx.get("context_str", ""),
            evidence=ctx.get("evidence", []),
            confidence=float(ctx.get("confidence", 0.0) or 0.0),
            file_filter=file_filter,
        )

        if (
            not assessment["answerable"]
            and not assessment.get("scope_blocked")
            and self._should_attempt_corrective_retry(resolved_query, resolved_task, file_filter, accessible_files)
        ):
            retry = self._corrective_retry(
                resolved_query,
                resolved_task,
                file_filter=file_filter,
                accessible_files=accessible_files,
            )
            if retry is not None:
                ctx, assessment = retry

        if not assessment["answerable"]:
            message = self.KL_SCOPE_MESSAGE if assessment.get("scope_blocked") else self.ADMIN_UPDATE_MESSAGE
            return self._direct_plan(
                intent="DOMAIN" if file_filter or self._looks_domain_related(resolved_query) else "GENERAL",
                answer=message,
                confidence=float(assessment.get("confidence", ctx.get("confidence", 0.0)) or 0.0),
                evidence=ctx.get("evidence", []),
                session_updates={"last_user_query": q, "last_file_filter": file_filter},
            )

        style = self._get_dynamic_style_instruction(resolved_task, resolved_query)

        prompt = self.qa_prompt_tmpl.format(
            context_str=ctx.get("context_str", ""),
            query_str=resolved_query,
            style_instruction=style,
        )

        return {
            "intent": "DOMAIN",
            "prompt": prompt,
            "sources": ctx.get("sources", []),
            "evidence": ctx.get("evidence", []),
            "bleu_score": 0.0,
            "confidence": float(ctx.get("confidence", 0.0) or 0.0),
            "chart_data": None,
            "resolved_query": resolved_query,
            "session_updates": self._build_session_state_updates(
                raw_query=q,
                resolved_query=resolved_query,
                answer_text=None,
                task_type=resolved_task,
                file_filter=file_filter,
                evidence=ctx.get("evidence", []),
            ),
        }
