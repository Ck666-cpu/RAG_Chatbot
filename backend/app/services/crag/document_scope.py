"""Answering from one selected document (the "Document scope" menu).

Part of CRAGService (see app/services/crag_service.py); methods use `self`
for helpers defined in the sibling mixins.
"""
from typing import List, Dict, Any, Optional
import re
from difflib import SequenceMatcher


class DocumentScopeMixin:
    def _load_scope_document_text(self, file_name: Optional[str]) -> str:
        if not file_name:
            return ""
        doc_text = self._load_doc_text(file_name)
        if not doc_text.strip() and hasattr(self.vector_service, "get_file_chunks"):
            try:
                chunks = self.vector_service.get_file_chunks(file_name)
                if chunks:
                    doc_text = "\n\n".join(chunks)
            except Exception:
                pass
        return (doc_text or "").strip()

    def _split_document_for_scope(self, doc_text: str, chunk_size: int = 1400, overlap: int = 220) -> List[str]:
        text = (doc_text or "").strip()
        if not text:
            return []
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        if not paragraphs:
            paragraphs = [text]
        chunks: List[str] = []
        current = ""
        for para in paragraphs:
            if len(current) + len(para) + 2 <= chunk_size:
                current = f"{current}\n\n{para}".strip()
                continue
            if current:
                chunks.append(current)
                tail = current[-overlap:] if overlap > 0 else ""
                current = f"{tail}\n\n{para}".strip()
            else:
                current = para[:chunk_size]
        if current:
            chunks.append(current)
        return chunks[:80]

    def _score_doc_chunk(self, chunk: str, query: str) -> float:
        chunk_norm = self._normalize_text_for_match(chunk)
        query_norm = self._normalize_text_for_match(query)
        if not chunk_norm or not query_norm:
            return 0.0
        keywords = self._extract_query_keywords(query_norm)
        phrases = self._extract_query_phrases(query_norm)
        score = 0.0
        for phrase in phrases[:8]:
            if phrase in chunk_norm:
                score += 3.0
        for kw in keywords[:12]:
            if kw in chunk_norm:
                score += 1.0
        score += SequenceMatcher(None, query_norm[:220], chunk_norm[:800]).ratio()
        return score

    def _select_doc_scope_context(self, doc_text: str, query: str, is_summary: bool) -> str:
        text = (doc_text or "").strip()
        if not text:
            return ""
        if is_summary:
            if len(text) <= 18000:
                return text
            return text[:12000] + "\n...\n" + text[-4000:]

        chunks = self._split_document_for_scope(text)
        if not chunks:
            return text[:16000]

        scored = []
        for idx, chunk in enumerate(chunks):
            scored.append((self._score_doc_chunk(chunk, query), idx, chunk))
        scored.sort(key=lambda item: item[0], reverse=True)
        chosen = sorted(scored[:5], key=lambda item: item[1])
        selected = [item[2] for item in chosen if item[0] > 0]
        if not selected:
            selected = [c for _, _, c in sorted(scored[:3], key=lambda item: item[1])]
        context = "\n\n---\n\n".join(selected)
        if len(context) > 16000:
            context = context[:16000]
        return context

    def _should_use_selected_document(
        self,
        query: str,
        file_filter: Optional[str],
        session_state: Optional[Dict[str, Any]] = None,
    ) -> bool:
        if not file_filter:
            return False
        q = self._normalize_query(query)
        if not q or self._is_scope_help_query(q):
            return False
        if self._is_doc_scoped_qna_query(q) or self._is_doc_summary_query(q):
            return True
        state = session_state or {}
        if state.get("last_file_filter") == file_filter and (self._is_followup_marker(q) or len(q.split()) <= 10):
            return True
        if self._detect_task_type(q, file_filter=file_filter) in {"qa", "guidance", "comparison", "followup", "doc_summary"}:
            return True
        return False

    def _build_doc_scope_prompt(
        self,
        query: str,
        file_filter: str,
        resolved_query: Optional[str] = None,
        history: Optional[List[str]] = None,
        session_state: Optional[Dict[str, Any]] = None,
    ) -> Optional[dict]:
        if not file_filter or not self._should_use_selected_document(query, file_filter, session_state=session_state):
            return None
        doc_text = self._load_scope_document_text(file_filter)
        if not doc_text:
            return None

        effective_query = self._normalize_query(resolved_query or query)
        is_summary = self._is_doc_summary_query(query)
        scoped_context = self._select_doc_scope_context(doc_text, effective_query, is_summary=is_summary)
        if not scoped_context:
            return None

        instruction = (
            "Summarize the selected document only. Provide 4-8 concise bullet points covering the main purpose, key facts, clauses, and important terms."
            if is_summary else
            "Answer the user's question using ONLY the selected document text. Quote or paraphrase only what is supported by the document. If the selected passages do not support the answer, reply exactly with the fallback message."
        )
        prompt = (
            "<|user|>\n"
            "ROLE: You are a document-grounded assistant.\n"
            "TASK: Use ONLY the selected document text to answer.\n"
            f"If the selected document text does not support the answer, reply exactly: {self.ADMIN_UPDATE_MESSAGE}\n"
            "Do not use outside knowledge. Keep the answer concise and useful.\n"
            "Use bullet points only when they fit the question.\n\n"
            f"Selected document: {file_filter}\n"
            f"Instruction: {instruction}\n"
            "Selected document passages:\n"
            f"{scoped_context}\n\n"
            f"Question: {query}\n"
            "<|end|>\n<|assistant|>\n"
        )
        evidence_excerpt = scoped_context

        query_keywords = self._extract_query_keywords(effective_query)
        match_count = sum(1 for kw in query_keywords if kw in scoped_context.lower())
        dynamic_confidence = round(min(0.98, 0.55 + (0.15 * match_count)), 2)

        return {
            "prompt": prompt,
            "sources": [f"{file_filter} (selected document)"],
            "evidence": [{"file_name": file_filter, "page_label": "doc", "score": 1.0, "excerpt": evidence_excerpt}],
            "confidence": 0.95 if is_summary else dynamic_confidence,
        }
