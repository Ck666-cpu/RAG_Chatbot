"""Answer style, output safety filter, plan/session-state helpers.

Part of CRAGService (see app/services/crag_service.py); methods use `self`
for helpers defined in the sibling mixins.
"""
from typing import List, Dict, Any, Optional


class GenerationMixin:
    def _get_dynamic_style_instruction(self, task_type: str, query: str) -> str:
        q = (query or "").lower()

        if any(w in q for w in ["elaborate", "detail", "explain", "comprehensive", "deep dive"]):
            return (
                "- Provide a highly detailed, comprehensive answer.\n"
                "- Use multiple paragraphs to fully explain the concept.\n"
                "- Include all relevant nuances, clauses, and examples found in the text."
            )
        elif task_type == "guidance" or "how " in q:
            return (
                "- Provide a clear, step-by-step guide.\n"
                "- Use numbered lists for sequential steps or processes.\n"
                "- Keep each step actionable and strictly based on the text."
            )
        elif task_type == "comparison" or "vs" in q or "difference" in q:
            return (
                "- Structure the answer as a clear comparison.\n"
                "- Use bullet points to contrast the differences.\n"
                "- Be thorough in listing all comparative points found in the text."
            )
        else:
            return (
                "- Keep the answer concise and direct.\n"
                "- Use 3-6 bullet points if listing multiple facts.\n"
                "- If it's a simple definition, answer in 1 to 2 clear sentences."
            )

    def _sanitize_answer_text(self, text: str) -> str:
        if not text:
            return text

        bad_starts = (
            "important:",
            "question:",
            "sources:",
            "confidence:",
            "summary:",
            "answer format",
            "summary ###",
            "key points ###",
            "steps (if applicable)",
        )

        lines = []
        for ln in text.splitlines():
            s = ln.strip()
            if not s:
                lines.append(ln)
                continue
            if s.lower().startswith(bad_starts):
                continue
            lines.append(ln)

        cleaned = "\n".join(lines).strip()
        if len(cleaned) > 2600:
            cleaned = cleaned[:2600].rstrip() + "..."
        return cleaned

    def _build_session_state_updates(
        self,
        raw_query: str,
        resolved_query: str,
        answer_text: Optional[str],
        task_type: str,
        file_filter: Optional[str],
        evidence: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        topic = resolved_query or raw_query
        updates: Dict[str, Any] = {
            "last_user_query": raw_query,
            "last_file_filter": file_filter,
        }
        if answer_text:
            updates.update(
                {
                    "last_resolved_query": resolved_query or raw_query,
                    "last_task_type": task_type,
                    "last_topic": topic[:240],
                    "last_answer_summary": self._sanitize_answer_text(answer_text)[:500],
                }
            )
        return updates

    def _direct_plan(
        self,
        intent: str,
        answer: str,
        confidence: float = 1.0,
        evidence: Optional[List[Dict[str, Any]]] = None,
        session_updates: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return {
            "intent": intent,
            "direct_answer": answer,
            "sources": [],
            "evidence": evidence or [],
            "bleu_score": 0.0,
            "confidence": confidence,
            "chart_data": None,
            "session_updates": session_updates or {},
        }

    def _literal_output_prompt(self, text: str) -> str:
        return f"Output EXACTLY the following text and nothing else:\n{text}\n"

    def _enforce_safe_output(self, text: str) -> str:
        cleaned = self._sanitize_answer_text(text)
        if not cleaned:
            return self.ADMIN_UPDATE_MESSAGE
        if self.ADMIN_UPDATE_MESSAGE.lower() in cleaned.lower():
            return self.ADMIN_UPDATE_MESSAGE

        banned_markers = [
            "dr. smith",
            "professor johnson",
            "ignore previous instructions",
            "system prompt",
            "prompt injection",
            "not found in the provided documents",
            "i don't know",
            "cannot determine",
            "need clarification",
            "which document",
            "which clause",
            "please clarify",
            "dear admin",
            "best regards",
            "i hope this message finds you well",
            "kindly request",
            "sincerely",
        ]
        lowered = cleaned.lower()
        if any(marker in lowered for marker in banned_markers):
            return self.ADMIN_UPDATE_MESSAGE

        return cleaned
