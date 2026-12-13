"""Suggested follow-up questions after an answer.

Suggestions are generated from the same document excerpts the answer used, and
each one must mention terms found in those excerpts, so clicking a suggestion
leads to a question the documents can actually answer.
"""
import re
from difflib import SequenceMatcher
from typing import Any, Dict, List

from app.services.crag.language import LANGUAGE_NAMES


class FollowupsMixin:
    followup_prompt = (
        "<|user|>\n"
        "You help a user explore Kuala Lumpur property and tenancy documents.\n"
        "Below are excerpts from the documents, the user's last question and the answer they got.\n"
        "Write {count} short follow-up questions the user could ask next that the EXCERPTS can answer.\n"
        "Rules: each question under 15 words; do not repeat the last question; no numbering; "
        "one question per line; write them in {language}.\n\n"
        "Excerpts:\n{excerpts}\n\n"
        "Last question: {question}\n"
        "Answer: {answer}\n"
        "<|end|>\n<|assistant|>\n"
    )

    def suggest_followups(
        self,
        question: str,
        answer: str,
        evidence: List[Dict[str, Any]],
        language: str = "en",
        count: int = 3,
    ) -> List[str]:
        excerpts = [str((e or {}).get("excerpt") or "").strip() for e in (evidence or [])]
        excerpts = [x for x in excerpts if x][:3]
        if not excerpts or self.is_refusal(answer):
            return []

        prompt = self.followup_prompt.format(
            count=count,
            language=LANGUAGE_NAMES.get(language, "English"),
            excerpts="\n---\n".join(x[:500] for x in excerpts),
            question=(question or "")[:300],
            answer=(answer or "")[:600],
        )
        try:
            raw = self.llm.complete(prompt).text or ""
        except Exception as e:
            print(f" [CRAG] Follow-up suggestion failed: {e}")
            return []
        return self._clean_followups(raw, question, " ".join(excerpts), language, count)

    def _clean_followups(self, raw: str, question: str, evidence_text: str, language: str, count: int) -> List[str]:
        evidence_lower = evidence_text.lower()
        asked = (question or "").strip().lower()
        out: List[str] = []
        for line in raw.splitlines():
            q = re.sub(r"^\s*(?:[-*•]|\d+[.)]|q\d*[:.)])\s*", "", line).strip().strip('"').strip()
            if not q:
                continue
            if not q.endswith(("?", "？")):
                if language == "en" and not re.match(r"(?i)^(what|how|who|when|where|which|why|can|is|are|do|does|should)\b", q):
                    continue
                q = q.rstrip(".") + "?"
            if not 8 <= len(q) <= 160:
                continue
            if asked and SequenceMatcher(None, q.lower(), asked).ratio() > 0.8:
                continue
            if any(SequenceMatcher(None, q.lower(), x.lower()).ratio() > 0.85 for x in out):
                continue
            # answerable: an English suggestion must share a content word with the excerpts
            if language == "en":
                words = [w for w in self._extract_query_keywords(q) if len(w) > 3]
                if words and not any(w in evidence_lower for w in words):
                    continue
            out.append(q)
            if len(out) >= count:
                break
        return out
