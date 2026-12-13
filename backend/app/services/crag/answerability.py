"""The CRAG answerability check (is the retrieved context enough to answer?) and the grounding score.

Part of CRAGService (see app/services/crag_service.py); methods use `self`
for helpers defined in the sibling mixins.
"""
from typing import List, Dict, Any, Optional
import re
from collections import Counter
from difflib import SequenceMatcher


class AnswerabilityMixin:
    def _needs_party_names(self, query: str) -> bool:
        q = query.lower()
        return self._contains_any_term(q, ["tenant name", "tenants' name", "owner name", "landlord name", "party name", "parties"])

    def _context_mentions_party_names(self, context: str) -> bool:
        c = (context or "").lower()
        return self._contains_any_term(c, ["tenant", "landlord", "party", "parties", "owner", "name"])

    def _has_relevant_coverage(self, query: str, context: str, file_filter: Optional[str] = None) -> bool:
        q = (query or "").lower()
        c = (context or "").lower().strip()
        if not c:
            return False

        task = self._detect_task_type(q, file_filter=file_filter)
        if file_filter and task == "doc_summary":
            return len(c.split()) >= 20

        query_keywords = self._extract_query_keywords(q)
        named_terms = self._extract_named_entities(q)
        location_terms = self._extract_location_candidates(q)

        if named_terms and not all(term in c for term in named_terms):
            return False

        if task == "general_world":
            return False

        if location_terms and self._looks_domain_related(q):
            if not any(term in c for term in location_terms):
                return False

        if any(term in q for term in ["who", "name", "party", "parties", "landlord", "tenant"]):
            if not self._context_mentions_party_names(c):
                return False

        overlap = sum(1 for kw in query_keywords if kw in c)
        if task in {"search", "qa", "comparison", "guidance"}:
            return overlap >= 1
        return overlap >= 1 or bool(file_filter)

    def _extract_query_keywords(self, query: str) -> List[str]:
        stop = {
            "what", "when", "where", "which", "about", "there", "their", "please", "clearer", "detail", "more",
            "this", "document", "file", "tell", "talk", "list", "show", "give", "into", "with", "from", "that",
            "these", "those", "them", "they", "then", "explain", "elaborate", "continue"
        }
        words = [w for w in re.findall(r"\b[a-zA-Z]{3,}\b", (query or "").lower()) if w not in stop]
        return list(dict.fromkeys(words))[:12]

    def _extract_named_entities(self, query: str) -> List[str]:
        q = (query or "").lower()
        entities = []
        for token in self._extract_query_keywords(q):
            if token not in self.DOMAIN_TERMS and token not in {"kuala", "lumpur"}:
                entities.append(token)
        return list(dict.fromkeys(entities))[:4]

    def _extract_location_candidates(self, query: str) -> List[str]:
        q = (query or "").lower()
        candidates = []
        for phrase in re.findall(r"\b[a-zA-Z]{4,}(?:\s+[a-zA-Z]{4,})?\b", q):
            phrase = phrase.strip()
            if phrase in self.DOMAIN_TERMS:
                continue
            if phrase in {"real estate", "kuala lumpur", "this document", "selected document"}:
                continue
            if phrase in {"malaysia"}:
                continue
            if any(w in phrase for w in ["document", "property", "tenancy", "agreement", "house", "estate"]):
                continue
            candidates.append(phrase)
        return list(dict.fromkeys(candidates))[:4]

    def _entity_coverage_ok(self, query: str, context: str) -> bool:
        entities = self._extract_named_entities(query)
        if not entities:
            return True
        c = (context or "").lower()
        return all(ent in c for ent in entities)

    def _assess_answerability(
        self,
        query: str,
        task_type: str,
        context: str,
        evidence: List[Dict[str, Any]],
        confidence: float,
        file_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        c = (context or "").strip()
        if not c:
            return {"answerable": False, "confidence": confidence}
        if task_type == "general_world" and not file_filter:
            return {"answerable": False, "confidence": 0.0}
        if confidence < 0.28:
            return {"answerable": False, "confidence": confidence}

        semantic_check = self._post_retrieval_answerability_verification(
            query=query,
            task_type=task_type,
            context=c,
            evidence=evidence,
            confidence=confidence,
            file_filter=file_filter,
        )

        if task_type == "followup":
            phrase_overlap = self._phrase_overlap_count(query, c)
            semantic_support = float(semantic_check.get("semantic_support", 0.0) or 0.0)
            if evidence and (confidence >= 0.35 or semantic_support >= 0.32 or phrase_overlap >= 1):
                return {"answerable": True, "confidence": max(confidence, semantic_support, 0.65)}

        entity_ok = self._entity_coverage_ok(query, c)
        keyword_ok = self._has_relevant_coverage(query, c, file_filter=file_filter)
        party_ok = (not self._needs_party_names(query)) or self._context_mentions_party_names(c)
        excerpt_text = "\n".join([(item.get("excerpt", "") if isinstance(item, dict) else "") for item in (evidence or [])])
        excerpt_ok = True
        if excerpt_text:
            excerpt_ok = self._has_relevant_coverage(query, excerpt_text, file_filter=file_filter) or bool(semantic_check.get("answerable"))

        direct_definition_like = task_type == "qa" and len(self._extract_query_keywords(query)) <= 5
        threshold = 0.48 if direct_definition_like and not file_filter else 0.62
        if entity_ok and keyword_ok and party_ok and excerpt_ok and confidence >= threshold:
            return {"answerable": True, "confidence": confidence}

        if semantic_check.get("answerable") and party_ok:
            return {"answerable": True, "confidence": max(confidence, float(semantic_check.get("semantic_support", 0.0) or 0.0))}

        return {"answerable": False, "confidence": confidence}

    def _compute_bleu_like(self, answer: str, evidence_text: str) -> float:
        ans_tokens = re.findall(r"\b\w+\b", (answer or "").lower())
        ev_tokens = re.findall(r"\b\w+\b", (evidence_text or "").lower())
        if not ans_tokens or not ev_tokens:
            return 0.0

        ans_counts = Counter(ans_tokens)
        ev_counts = Counter(ev_tokens)
        overlap = sum(min(count, ev_counts.get(tok, 0)) for tok, count in ans_counts.items())
        precision = overlap / max(len(ans_tokens), 1)
        bp = min(1.0, len(ev_tokens) / max(len(ans_tokens), 1))
        return round(precision * bp, 4)

    def _normalize_text_for_match(self, text: str) -> str:
        return re.sub(r"\s+", " ", (text or "").lower()).strip()

    def _extract_query_phrases(self, query: str) -> List[str]:
        q = self._normalize_text_for_match(query)
        if not q:
            return []

        domain_phrases = sorted(
            [term.lower() for term in self.DOMAIN_TERMS if " " in term],
            key=len,
            reverse=True,
        )
        phrases: List[str] = []
        for phrase in domain_phrases:
            if phrase in q and phrase not in phrases:
                phrases.append(phrase)

        tokens = re.findall(r"\b[a-zA-Z]{3,}\b", q)
        skip = {
            "what", "when", "where", "which", "who", "how",
            "this", "that", "these", "those",
            "show", "tell", "give", "list", "about", "with", "from", "please"
        }

        for n in (3, 2):
            for i in range(max(0, len(tokens) - n + 1)):
                gram_tokens = tokens[i:i + n]
                if any(tok in skip for tok in gram_tokens):
                    continue
                gram = " ".join(gram_tokens)
                if len(gram) >= 8 and gram not in phrases:
                    phrases.append(gram)

        return phrases[:12]

    def _phrase_overlap_count(self, query: str, text: str) -> int:
        phrases = self._extract_query_phrases(query)
        normalized_text = self._normalize_text_for_match(text)
        return sum(1 for phrase in phrases if phrase in normalized_text)

    def _semantic_similarity_score(self, query: str, text: str) -> float:
        q_norm = self._normalize_text_for_match(query)
        t_norm = self._normalize_text_for_match(text)
        if not q_norm or not t_norm:
            return 0.0

        q_tokens = set(self._extract_query_keywords(q_norm))
        t_tokens = set(re.findall(r"\b[a-zA-Z]{3,}\b", t_norm))
        lexical_jaccard = (len(q_tokens & t_tokens) / max(len(q_tokens | t_tokens), 1)) if q_tokens else 0.0
        seq_ratio = SequenceMatcher(None, q_norm, t_norm[:1500]).ratio()
        phrase_bonus = min(0.35, 0.12 * self._phrase_overlap_count(q_norm, t_norm))
        return round(min(1.0, (0.55 * lexical_jaccard) + (0.45 * seq_ratio) + phrase_bonus), 4)

    def _entity_match_count(self, query: str, text: str) -> int:
        entities = self._extract_named_entities(query)
        normalized_text = self._normalize_text_for_match(text)
        return sum(1 for ent in entities if ent in normalized_text)

    def _post_retrieval_answerability_verification(
        self,
        query: str,
        task_type: str,
        context: str,
        evidence: List[Dict[str, Any]],
        confidence: float,
        file_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        normalized_context = self._normalize_text_for_match(context)
        if not normalized_context:
            return {"answerable": False, "reason": "empty_context"}

        phrase_overlap = self._phrase_overlap_count(query, normalized_context)
        semantic_support = max(
            [float(item.get("semantic_similarity", 0.0) or 0.0) for item in evidence if isinstance(item, dict)],
            default=0.0,
        )
        if semantic_support == 0.0 and evidence:
            semantic_support = max(
                self._semantic_similarity_score(query, (item.get("excerpt", "") if isinstance(item, dict) else ""))
                for item in evidence
            )

        entity_hits = self._entity_match_count(query, normalized_context)
        query_entities = self._extract_named_entities(query)
        keyword_overlap = sum(1 for kw in self._extract_query_keywords(query) if kw in normalized_context)

        if task_type == "general_world" and not file_filter:
            return {"answerable": False, "reason": "general_world"}

        if file_filter and task_type in {"doc_summary", "doc_qa", "guidance"}:
            if confidence >= 0.32 and (phrase_overlap >= 1 or semantic_support >= 0.34 or keyword_overlap >= 1):
                return {"answerable": True, "reason": "scoped_support", "semantic_support": semantic_support}

        if query_entities:
            required = 1 if file_filter else max(1, len(query_entities) - 1)
            if entity_hits < required and semantic_support < (0.40 if file_filter else 0.55):
                return {"answerable": False, "reason": "entity_mismatch", "semantic_support": semantic_support}

        if task_type == "guidance":
            if semantic_support >= (0.42 if file_filter else 0.50) or phrase_overlap >= 1:
                return {"answerable": True, "reason": "guidance_partial_support", "semantic_support": semantic_support}

        if task_type in {"qa", "doc_qa", "comparison", "search"}:
            if keyword_overlap >= 1 or phrase_overlap >= 1 or semantic_support >= (0.36 if file_filter else 0.50):
                return {"answerable": True, "reason": "semantic_or_phrase_support", "semantic_support": semantic_support}

        return {"answerable": False, "reason": "insufficient_support", "semantic_support": semantic_support}

    def _compute_grounding_score(self, answer: str, evidence: List[Dict[str, Any]], query: str = "") -> float:
        if not answer or not evidence:
            return 0.0

        # 1. Combine evidence to allow for multi-chunk synthesis without penalty
        evidence_text = "\n".join(
            [(item.get("excerpt", "") if isinstance(item, dict) else "") for item in evidence]
        )
        normalized_evidence = self._normalize_text_for_match(evidence_text)
        normalized_answer = self._normalize_text_for_match(answer)

        # 2. Lexical Precision: What % of the LLM's generated words are in the context?
        # Uses your existing BLEU logic which safely handles overall word counts.
        lexical_score = self._compute_bleu_like(answer, evidence_text)
        
        # 3. Phrase Overlap: Did the LLM maintain specific domain phrases?
        phrases = self._extract_query_phrases(answer)
        if phrases:
            phrase_hits = sum(1 for phrase in phrases if phrase in normalized_evidence)
            phrase_score = phrase_hits / max(len(phrases), 1)
        else:
            phrase_score = 1.0

        # 4. Strict Fact/Number Checking (Hallucination Detection)
        # Finds standalone numbers (prices, days, percentages, clauses) in the answer
        numbers = re.findall(r'\b\d+(?:\.\d+)?\b', normalized_answer)
        number_penalty = 0.0
        if numbers:
            missing_numbers = sum(1 for num in numbers if num not in normalized_evidence)
            # Subtract up to 40% if the LLM makes up numbers not found in the evidence
            number_penalty = (missing_numbers / len(numbers)) * 0.40

        # 5. Final Calculation
        score = (0.75 * lexical_score) + (0.25 * phrase_score) - number_penalty
        
        # Ensure the score stays within the valid 0.0 to 1.0 range
        return round(max(0.0, min(1.0, score)), 4)
