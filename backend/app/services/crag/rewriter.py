"""Query rewriting: follow-ups into standalone questions, and the corrective retry of CRAG.

Part of CRAGService (see app/services/crag_service.py); methods use `self`
for helpers defined in the sibling mixins.
"""
from typing import List, Dict, Any, Optional
import re
from app.core.config import settings


class RewriterMixin:
    # corrective step (the "C" in CRAG)
    def _should_attempt_corrective_retry(
        self,
        query: str,
        task_type: str,
        file_filter: Optional[str],
        accessible_files: Optional[List[str]],
    ) -> bool:
        if not settings.CORRECTIVE_RETRY:
            return False
        if accessible_files is not None and len(accessible_files) == 0:
            return False
        if task_type == "general_world":
            return False
        return bool(file_filter) or self._looks_domain_related(query)

    def _corrective_retry(
        self,
        query: str,
        task_type: str,
        file_filter: Optional[str] = None,
        accessible_files: Optional[List[str]] = None,
    ) -> Optional[tuple]:
        """
        When the first retrieval is judged not answerable, rewrite the query once
        into document-style wording and retrieve again, instead of refusing
        immediately. Returns (ctx, assessment) if the retry is answerable.
        """
        try:
            raw = self.llm.complete(self.corrective_rewrite_prompt.format(query_str=query)).text
        except Exception as e:
            print(f" [CRAG] Corrective rewrite failed: {e}")
            return None

        rewritten = self._clean_rewrite((raw or "").strip().splitlines()[0] if (raw or "").strip() else "", query)
        rewritten = self._normalize_query(rewritten)
        if not rewritten or rewritten.lower() == query.lower():
            return None

        print(f" [CRAG] Corrective retry: {query!r} -> {rewritten!r}")
        ctx = self._retrieve_context(
            rewritten,
            original_query=rewritten,
            file_filter=file_filter,
            accessible_files=accessible_files,
        )
        assessment = self._assess_answerability(
            query=rewritten,
            task_type=task_type,
            context=ctx.get("context_str", ""),
            evidence=ctx.get("evidence", []),
            confidence=float(ctx.get("confidence", 0.0) or 0.0),
            file_filter=file_filter,
        )
        if assessment.get("answerable"):
            return ctx, assessment
        return None

    def _rewrite_scoped_query(
        self,
        query: str,
        history: List[str],
        file_filter: Optional[str],
        session_state: Optional[Dict[str, Any]] = None,
    ) -> str:
        q = (query or "").strip()
        if not file_filter:
            return q

        ql = self._normalize_query(q)
        state = session_state or {}

        if self._looks_specific_scoped_question(ql) and not self._is_followup_marker(ql):
            return q

        if self._is_generic_scoped_prompt(ql):
            if any(term in ql for term in ["summarize", "summary", "overview", "main point", "main points"]):
                return "selected document overview summary purpose key points important clauses obligations dates names amounts"

            if any(term in ql for term in ["what is this document about", "what is this file about", "document talk about", "what does this document talk about"]):
                return "selected document overview summary purpose key points important clauses obligations dates names amounts"

        if self._is_followup_marker(ql):
            anchor = self._normalize_query((state.get("last_resolved_query") or ""))
            last_file_filter = state.get("last_file_filter")

            if anchor and (last_file_filter == file_filter or not last_file_filter):
                if any(term in ql for term in ["more", "detail", "elaborate", "explain", "continue", "clarify"]):
                    return f"{anchor} in the selected document with more detail and explanation"
                return f"{anchor} in the selected document"

            for item in reversed(history[-8:]):
                if isinstance(item, str) and item.lower().startswith("user:"):
                    prev = self._normalize_query(item.split(":", 1)[1].strip())
                    if prev and prev != ql:
                        if self._looks_specific_scoped_question(prev):
                            return prev
                        return f"{prev} in the selected document"

            return "selected document overview summary key points details"

        return q

    def _clean_rewrite(self, rewrite: str, original: str) -> str:
        clean = re.sub(r"^(Rewritten Question:|Rewritten:|Question:)", "", rewrite, flags=re.IGNORECASE).strip()
        clean = clean.strip('"').strip("'")
        if len(clean) > max(len(original) * 4, 200):
            return original
        return clean if clean else original

    def _history_to_turns(self, history: List[str]) -> List[Dict[str, str]]:
        turns: List[Dict[str, str]] = []
        for item in history or []:
            if not isinstance(item, str) or ":" not in item:
                continue
            role, content = item.split(":", 1)
            role = role.strip().lower()
            if role not in {"user", "assistant", "system"}:
                continue
            turns.append({"role": role, "content": content.strip()})
        return turns

    def _session_memory_text(self, session_state: Optional[Dict[str, Any]], file_filter: Optional[str]) -> str:
        state = session_state or {}
        lines = []
        for key in ["last_resolved_query", "last_topic", "last_answer_summary", "last_file_filter", "last_task_type"]:
            value = state.get(key)
            if value:
                lines.append(f"{key}: {value}")
        if file_filter:
            lines.append(f"current_file_filter: {file_filter}")
        return "\n".join(lines) or "NONE"

    def _rewrite_dependent_query(
        self,
        query: str,
        history: List[str],
        session_state: Optional[Dict[str, Any]] = None,
        file_filter: Optional[str] = None,
    ) -> str:
        normalized_query = self._normalize_query(query)
        if self._looks_domain_related(normalized_query) and not self._is_followup_marker(normalized_query):
            return normalized_query

        turns = self._history_to_turns(history)
        if not turns and not (session_state or {}).get("last_resolved_query"):
            return self.ADMIN_UPDATE_MESSAGE

        last_resolved = self._normalize_query((session_state or {}).get("last_resolved_query") or "")
        last_topic = self._normalize_query((session_state or {}).get("last_topic") or "")
        last_answer_summary = self._normalize_query((session_state or {}).get("last_answer_summary") or "")
        last_domain_user = ""
        for turn in reversed(turns[-8:]):
            content_norm = self._normalize_query(turn.get("content", ""))
            if turn.get("role") == "user" and content_norm:
                if self._looks_domain_related(content_norm) or self._detect_task_type(content_norm, file_filter=file_filter) in {"doc_summary", "qa", "guidance", "search", "comparison"}:
                    last_domain_user = content_norm
                    break

        history_str = "\n".join([f"{turn['role'].capitalize()}: {turn['content']}" for turn in turns[-8:]]) or "NONE"
        session_str = self._session_memory_text(session_state, file_filter)
        search_query = ""
        try:
            raw_rewrite = self.llm.complete(
                self.multiquery_prompt.format(
                    session_str=session_str,
                    history_str=history_str,
                    query_str=normalized_query,
                )
            ).text.strip()
            if raw_rewrite.strip().upper() == "NONE":
                raw_rewrite = ""
            search_query = self._clean_rewrite(raw_rewrite, normalized_query)
        except Exception:
            search_query = ""

        if not search_query or search_query == normalized_query:
            for candidate in [last_resolved, last_domain_user, last_topic, last_answer_summary]:
                if candidate:
                    return candidate
            return self.ADMIN_UPDATE_MESSAGE

        if self._detect_task_type(search_query, file_filter=file_filter) == "general_world" and not self._looks_domain_related(search_query) and not file_filter:
            for candidate in [last_resolved, last_domain_user, last_topic, last_answer_summary]:
                if candidate:
                    return candidate
            return self.ADMIN_UPDATE_MESSAGE

        return search_query
