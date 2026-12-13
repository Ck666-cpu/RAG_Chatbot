"""Retrieval: access-filtered vector search, BM25 + dense fusion, reranking, context building.

Part of CRAGService (see app/services/crag_service.py); methods use `self`
for helpers defined in the sibling mixins.
"""
from typing import List, Dict, Any, Optional
import re
import math
from collections import Counter
from llama_index.core.retrievers import VectorIndexRetriever
from app.core.config import settings


class RetrievalMixin:
    # retrieval / rag
    def _retrieve_nodes(
        self,
        search_query: str,
        file_filter: Optional[str] = None,
        accessible_files: Optional[List[str]] = None,
        similarity_top_k: Optional[int] = None,
    ) -> List[Any]:
        from llama_index.core.vector_stores import MetadataFilters, ExactMatchFilter
        from llama_index.core.vector_stores.types import FilterOperator, MetadataFilter

        # SECURITY: an explicit empty list means "this user may see no documents".
        # Never fall through to an unfiltered search over the whole collection.
        if accessible_files is not None and len(accessible_files) == 0:
            print(" [CRAG] User has no accessible documents; skipping retrieval.")
            return []
        if file_filter and accessible_files is not None and file_filter not in accessible_files:
            print(f" [CRAG] file_filter {file_filter!r} not in user's accessible files; skipping retrieval.")
            return []

        top_k = similarity_top_k or settings.RETRIEVAL_TOP_K

        filters_list = []
        if file_filter:
            filters_list.append(ExactMatchFilter(key="file_name", value=file_filter))
        elif accessible_files is not None:
            filters_list.append(MetadataFilter(key="file_name", operator=FilterOperator.IN, value=accessible_files))

        if filters_list:
            filters = MetadataFilters(filters=filters_list)
            retriever = VectorIndexRetriever(index=self.index, similarity_top_k=top_k, filters=filters)
        else:
            retriever = VectorIndexRetriever(index=self.index, similarity_top_k=top_k)

        nodes = retriever.retrieve(search_query)
        print(f" [CRAG] Retrieved {len(nodes)} nodes | filter={file_filter or 'ALL'} | query={search_query!r}")

        if nodes and settings.HYBRID_SEARCH:
            nodes = self._hybrid_fuse(search_query, nodes)

        if nodes:
            nodes = self.reranker.postprocess_nodes(nodes, query_str=search_query)
        return nodes

    @staticmethod
    def _bm25_tokens(text: str) -> List[str]:
        # keep clause numbers ("7.1"), amounts ("rm1,500") and words
        return re.findall(r"rm\s?[\d,]+(?:\.\d+)?|\d+(?:\.\d+)*|[a-z]{2,}", (text or "").lower())

    def _hybrid_fuse(self, query: str, nodes: List[Any]) -> List[Any]:
        """
        Lexical + dense fusion over the dense candidate pool.

        bge-small embeddings are weak on exact tokens such as clause numbers,
        RM amounts and party names. We score the candidates with BM25 and merge
        the two rankings with Reciprocal Rank Fusion, so a chunk that contains
        the exact term is promoted before the cross-encoder reranks the pool.
        """
        q_terms = [t for t in self._bm25_tokens(query) if len(t) > 2 or t[:1].isdigit()]
        if not q_terms or len(nodes) < 2:
            return nodes

        docs = [self._bm25_tokens(n.get_content()) for n in nodes]
        n_docs = len(docs)
        avg_len = (sum(len(d) for d in docs) / n_docs) or 1.0
        df = Counter()
        for d in docs:
            for t in set(d):
                df[t] += 1

        k1, b = 1.5, 0.75
        bm25 = []
        for d in docs:
            tf = Counter(d)
            dl = len(d) or 1
            score = 0.0
            for t in q_terms:
                if t not in tf:
                    continue
                idf = math.log(1 + (n_docs - df[t] + 0.5) / (df[t] + 0.5))
                score += idf * (tf[t] * (k1 + 1)) / (tf[t] + k1 * (1 - b + b * dl / avg_len))
            bm25.append(score)

        if max(bm25) <= 0:
            return nodes

        k = settings.HYBRID_RRF_K
        dense_rank = {id(n): r for r, n in enumerate(nodes)}
        # only chunks that actually contain a query term get a lexical rank
        lexical_order = sorted((i for i in range(n_docs) if bm25[i] > 0), key=lambda i: bm25[i], reverse=True)
        lexical_rank = {id(nodes[i]): r for r, i in enumerate(lexical_order)}

        def rrf(n: Any) -> float:
            score = 1.0 / (k + dense_rank[id(n)])
            if id(n) in lexical_rank:
                score += 1.0 / (k + lexical_rank[id(n)])
            return score

        return sorted(nodes, key=rrf, reverse=True)

    def _retrieve_context(
        self,
        search_query: str,
        original_query: Optional[str] = None,
        file_filter: Optional[str] = None,
        accessible_files: Optional[List[str]] = None,
    ) -> dict:
        nodes = self._retrieve_nodes(search_query, file_filter=file_filter, accessible_files=accessible_files)

        def sigmoid(x: float) -> float:
            return 1 / (1 + math.exp(-x))

        if not nodes:
            best_score = 0.0
        else:
            best_raw = nodes[0].score if nodes[0].score is not None else -999.0
            best_score = sigmoid(best_raw)

        if not nodes or best_score < settings.MIN_RETRIEVAL_SCORE:
            return {
                "context_str": "",
                "sources": [],
                "evidence": [],
                "confidence": best_score,
                "very_low_confidence": True,
            }

        context_parts: List[str] = []
        source_list: List[str] = []
        evidence_list: List[Dict[str, Any]] = []
        bad_prefixes = ("question:", "important:", "tips:", "note:", "sources:", "confidence:")

        for node in nodes:
            text = node.get_content()
            clean_lines = []
            for line in text.splitlines():
                if line.strip().lower().startswith(bad_prefixes):
                    continue
                clean_lines.append(line)

            cleaned_text = "\n".join(clean_lines).strip()
            _page = node.metadata.get("page_label")
            _clause = node.metadata.get("clause")
            _header = ""
            if _page and _page != "doc":
                _header = f"[Page {_page}" + (f" | Clause {_clause}" if _clause else "") + "]\n"
            elif _clause:
                _header = (f"[Clause {_clause}]" if _clause[:1].isdigit() else f"[Section: {_clause}]") + "\n"
            context_parts.append(_header + cleaned_text[:1100])

            file_name = node.metadata.get("file_name", "Unknown")
            page_label = node.metadata.get("page_label", "N/A")
            clause = node.metadata.get("clause") or ""
            raw_node_score = node.score if node.score is not None else -999.0
            norm_score = sigmoid(raw_node_score)

            clause_label = (f"Clause {clause}" if clause[:1].isdigit() else f"Section: {clause}") if clause else ""
            location = f"Page {page_label}" + (f", {clause_label}" if clause_label else "")
            source_list.append(f"{file_name} ({location}) - Score: {norm_score:.2f}")
            evidence_list.append({
                "file_name": file_name,
                "page_label": page_label,
                "clause": clause or None,
                "score": round(norm_score, 4),
                "excerpt": cleaned_text[:600],
            })

        context_str = "\n\n---\n\n".join(context_parts)
        query_entities = self._extract_named_entities(original_query or "") if original_query else []
        if query_entities and not self._entity_coverage_ok(original_query or "", context_str):
            return {
                "context_str": "",
                "sources": [],
                "evidence": [],
                "confidence": best_score,
                "very_low_confidence": True,
            }

        if original_query and file_filter and not self._has_relevant_coverage(original_query, context_str, file_filter=file_filter):
            phrase_overlap = self._phrase_overlap_count(original_query, context_str)
            semantic_support = max([float(item.get("score", 0.0) or 0.0) for item in evidence_list], default=0.0)
            if phrase_overlap < 1 and semantic_support < settings.SCOPED_SEMANTIC_SUPPORT:
                return {
                    "context_str": "",
                    "sources": [],
                    "evidence": [],
                    "confidence": best_score,
                    "very_low_confidence": True,
                }

        top_count = max(min(len(evidence_list), 3), 1)
        avg_top = sum(item["score"] for item in evidence_list[:3]) / top_count
        return {
            "context_str": context_str,
            "sources": source_list[:5],
            "evidence": evidence_list[:8],
            "confidence": max(best_score, avg_top),
            "very_low_confidence": best_score < settings.LOW_CONFIDENCE_SCORE,
        }

    def _build_context_from_nodes(self, nodes: List[Any]) -> str:
        bad_prefixes = ("question:", "important:", "tips:", "note:", "sources:", "confidence:")
        context_parts: List[str] = []

        for node in nodes:
            text = node.get_content()
            clean_lines = []
            for line in text.splitlines():
                if line.strip().lower().startswith(bad_prefixes):
                    continue
                clean_lines.append(line)
            cleaned_text = "\n".join(clean_lines).strip()
            context_parts.append(cleaned_text[:1100])

        return "\n\n---\n\n".join(context_parts)
