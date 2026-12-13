"""Intent classification (greeting / session / general / domain / follow-up) and task type detection.

Part of CRAGService (see app/services/crag_service.py); methods use `self`
for helpers defined in the sibling mixins.
"""
from typing import Optional
import re


class ClassifierMixin:
    # helpers
    def _is_doc_scoped_qna_query(self, query: str) -> bool:
        q = (query or "").lower().strip()
        if not q:
            return False
        patterns = [
            "this document", "this doc", "selected document", "selected doc", "this file",
            "summarize", "summary", "main point", "main points", "overview",
            "what is this document about", "what does this document",
            "what does the document", "what is this file about", "explain this document",
            "tell me about this document", "document talk about", "document about",
            "in the document", "in this document", "from this document", "according to the document",
            "what are the tips", "what is written", "what does it say", "which clause", "which section",
        ]
        if any(p in q for p in patterns):
            return True
        if len(q.split()) <= 8 and self._is_followup_marker(q):
            return True
        if q.startswith(("what does", "what is", "who is", "when is", "where is", "which ", "list ", "how many", "explain ")):
            return True
        return False

    def _looks_specific_scoped_question(self, query: str) -> bool:
        q = self._normalize_query(query)
        if not q:
            return False

        if re.search(
            r"\b(what|who|when|where|which|how many|how much|does|do|is|are|can|should)\b",
            q,
        ):
            keywords = self._extract_query_keywords(q)
            if len(keywords) >= 2:
                return True

        specific_markers = [
            "clause", "section", "term", "tenant", "landlord", "deposit", "rental",
            "lease", "agreement", "notice", "termination", "renewal", "utilities",
            "maintenance", "late fee", "arrears", "sublet", "sublease", "occupancy",
            "page", "table", "figure", "amount", "date", "name", "period",
        ]
        if any(marker in q for marker in specific_markers):
            return True

        if re.search(r"['\"].+?['\"]", query or ""):
            return True
        if re.search(r"\b\d+(\.\d+)?\b", q):
            return True

        return False

    def _is_generic_scoped_prompt(self, query: str) -> bool:
        q = self._normalize_query(query)
        if not q:
            return True

        generic_patterns = [
            "summarize",
            "summary",
            "overview",
            "main point",
            "main points",
            "what is this document about",
            "what is this file about",
            "explain this document",
            "tell me about this document",
            "document talk about",
            "what does this document talk about",
            "what is it about",
            "what does it say",
            "tell me more",
            "explain more",
            "elaborate",
            "continue",
            "clarify",
        ]
        if any(p in q for p in generic_patterns):
            return True

        if len(q.split()) <= 6 and self._is_followup_marker(q):
            return True

        return False

    def _is_doc_summary_query(self, query: str) -> bool:
        q = (query or "").lower()
        patterns = [
            "summarize", "summary", "overview", "main point", "main points",
            "what is this document about", "what is this file about",
            "what does this document talk about", "tell me about this document",
            "explain this document", "document talk about", "list out the elements",
            "list the elements", "key elements", "key sections", "list the clauses",
        ]
        return any(p in q for p in patterns)

    def _classify_input(self, query: str) -> str:
        q = (query or "").lower().strip()
        simple = q.strip("!.? ")

        greetings = {
            "hello", "hi", "hey", "thanks", "thank you", "bye",
            "good morning", "good afternoon", "good evening"
        }
        if simple in greetings:
            return "GREETING"
        words = simple.split()
        if 0 < len(words) <= 4 and not self._looks_domain_related(simple):
            if any(simple == g or simple.startswith(g + " ") for g in greetings):
                return "GREETING"

        # only treat it as SESSION when the user is actually introducing themselves;
        # "I am looking for the deposit clause" is a domain question, not a name.
        if self.extract_user_name(q) and not self._looks_domain_related(q):
            return "SESSION"

        if self._is_scope_help_query(q):
            return "GENERAL"

        task = self._detect_task_type(q)
        if task == "general_world":
            return "GENERAL"
        if task == "followup":
            return "DEPENDENT"
        if task in {"doc_summary", "search", "qa", "comparison", "guidance"}:
            return "DOMAIN"

        if self._looks_domain_related(q):
            return "DOMAIN"

        try:
            prompt = self.classify_prompt.format(query_str=query)
            response = self.llm.complete(prompt).text.strip().upper()
            if "GREETING" in response:
                return "GREETING"
            if "SESSION" in response:
                return "SESSION"
            if "DEPENDENT" in response:
                return "DEPENDENT"
            if "DOMAIN" in response:
                return "DOMAIN"
            return "GENERAL"
        except Exception:
            return "GENERAL"

    def _is_followup_marker(self, query: str) -> bool:
        q = self._normalize_query(query)
        patterns = [
            r"\b(elaborate|explain more|more detail|clarify|clearer|expand on|continue|go on)\b",
            r"^(what about|how about|and then|and |then )",
            r"\b(that|this|it|those|these|they)\b",
            r"^(why|how so|what do you mean)$",
        ]
        return any(re.search(pattern, q) for pattern in patterns)

    def _detect_task_type(self, query: str, file_filter: Optional[str] = None) -> str:
        q = (query or "").lower().strip()
        if not q:
            return "qa"
        if self._is_scope_help_query(q):
            return "general_world"
        if self._is_doc_summary_query(q):
            return "doc_summary"
        if re.search(r"\b(where is|location of|capital of|how far|distance to)\b", q) and not file_filter:
            # locations inside KL are in scope (answered from documents); others are not
            if not (self._is_kl_related_location(q) or self._contains_any_term(q, self.KL_TOPIC_TERMS)):
                return "general_world"
        if re.search(r"\b(which file|find document|find file|which document|show me where)\b", q):
            return "search"
        if re.search(r"\b(compare|difference between|vs)\b", q):
            return "comparison"
        if re.search(r"\b(how to|steps to|process of|guide to)\b", q):
            return "guidance"
        if len(q.split()) <= 8 and (re.search(r"^(what about|how about|and |then )", q) or self._is_followup_marker(q)):
            return "followup"
        return "qa"
