from __future__ import annotations

import json
import os
import re
from typing import List, Optional, Sequence, Set, Tuple

from llama_index.core import (
    Settings as LlamaSettings,
    SimpleDirectoryReader,
    StorageContext,
    VectorStoreIndex,
    Document,
)
from llama_index.vector_stores.qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.http import models

from app.core.config import settings


class VectorService:
    def __init__(self):
        print(" [VectorStore] Initializing Embedding Model & Settings...")

        # chunking tuned for small embedding models like bge-small
        LlamaSettings.chunk_size = settings.CHUNK_SIZE
        LlamaSettings.chunk_overlap = settings.CHUNK_OVERLAP

        # load embedding model locally (imported lazily: pulls in torch)
        from llama_index.embeddings.huggingface import HuggingFaceEmbedding

        LlamaSettings.embed_model = HuggingFaceEmbedding(model_name=settings.EMBEDDING_MODEL)
        print(" [VectorStore] Embedding Model Loaded.")

        if settings.QDRANT_PATH:
            os.makedirs(settings.QDRANT_PATH, exist_ok=True)
            print(f" [VectorStore] Using embedded Qdrant at {settings.QDRANT_PATH}")
            self.client = QdrantClient(path=settings.QDRANT_PATH)
        else:
            self.client = QdrantClient(url=settings.QDRANT_URL)
        self.collection_name = settings.COLLECTION_NAME
        # derive the vector size from the model so EMBEDDING_MODEL can be swapped
        # (e.g. BAAI/bge-m3 for Malay/Chinese queries) without code changes.
        try:
            self.vector_size = len(LlamaSettings.embed_model.get_text_embedding("dimension probe"))
        except Exception:
            self.vector_size = 384

        self._ensure_collection()

        self.vector_store = QdrantVectorStore(
            client=self.client,
            collection_name=self.collection_name,
        )
        self.storage_context = StorageContext.from_defaults(vector_store=self.vector_store)

    # core setup
    def _ensure_collection(self) -> None:
        if self.client.collection_exists(self.collection_name):
            try:
                info = self.client.get_collection(self.collection_name)
                vectors = info.config.params.vectors
                existing = getattr(vectors, "size", None)
                if existing and existing != self.vector_size:
                    raise RuntimeError(
                        f"Qdrant collection '{self.collection_name}' stores {existing}-dim vectors but "
                        f"EMBEDDING_MODEL '{settings.EMBEDDING_MODEL}' produces {self.vector_size}-dim vectors. "
                        "Set COLLECTION_NAME to a new name (or clear the collection) and re-ingest documents."
                    )
            except RuntimeError:
                raise
            except Exception as e:
                print(f" [VectorStore] Could not verify collection vector size: {e}")
        if not self.client.collection_exists(self.collection_name):
            print(f" [VectorStore] Collection '{self.collection_name}' not found. Creating it...")
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=self.vector_size,
                    distance=models.Distance.COSINE,
                ),
            )

    def get_index(self):
        self._ensure_collection()
        return VectorStoreIndex.from_vector_store(
            self.vector_store,
            storage_context=self.storage_context,
        )

    # filename helpers
    def _safe_filename(self, name: str) -> str:
        base = os.path.basename(name or "uploaded_file")
        base = base.replace("..", "")
        return base.strip()

    def _candidate_filename_values(self, filename: str) -> List[str]:
        """
        Try both the raw value and basename value, because metadata may contain
        either a clean filename or a full path depending on ingestion path.
        """
        raw = (filename or "").strip()
        base = self._safe_filename(raw)

        values = []
        for v in [raw, base]:
            if v and v not in values:
                values.append(v)
        return values

    def _extract_filename_from_payload(self, payload: dict) -> str:
        payload = payload or {}

        f_name = payload.get("file_name")
        if not f_name and isinstance(payload.get("metadata"), dict):
            f_name = payload["metadata"].get("file_name")

        if not f_name and "_node_content" in payload:
            try:
                node_data = json.loads(payload["_node_content"])
                f_name = (
                    node_data.get("metadata", {}).get("file_name")
                    or node_data.get("file_path")
                )
            except Exception:
                pass

        if not f_name:
            return ""

        return self._safe_filename(str(f_name))

    def _extract_chunk_text_from_payload(self, payload: dict) -> str:
        payload = payload or {}

        chunk_text = payload.get("text") or payload.get("document_text") or ""

        if not chunk_text and "_node_content" in payload:
            try:
                node_data = json.loads(payload["_node_content"])
                chunk_text = (
                    node_data.get("text")
                    or node_data.get("text_resource", {}).get("text", "")
                    or node_data.get("node", {}).get("text", "")
                )
            except Exception:
                pass

        return (chunk_text or "").strip()

    # ingestion
    def ingest_document(self, file_path: str, file_name_override: str = None) -> str:
        """
        Backward-compatible raw-file ingestion.
        Use ingest_text() when text has already been extracted (for example via Docling OCR).
        """
        self._ensure_collection()

        target_filename = self._safe_filename(file_name_override or os.path.basename(file_path))

        try:
            self.delete_file(target_filename)
        except Exception as e:
            print(f" [VectorStore] Warning: could not pre-delete '{target_filename}': {e}")

        documents = SimpleDirectoryReader(input_files=[file_path]).load_data()

        for doc in documents:
            doc.metadata["file_name"] = target_filename

        VectorStoreIndex.from_documents(
            documents,
            storage_context=self.storage_context,
            show_progress=True,
        )

        return f"Successfully ingested {len(documents)} pages from {target_filename}."

    def ingest_text(self, text: str, file_name: str) -> str:
        """
        Ingest already-extracted text directly into Qdrant.
        This is the correct path for Docling/PyPDF extracted content.
        """
        self._ensure_collection()
        target_filename = self._safe_filename(file_name)

        try:
            self.delete_file(target_filename)
        except Exception as e:
            print(f" [VectorStore] Warning: could not pre-delete '{target_filename}': {e}")

        cleaned_text = (text or "").strip()
        if not cleaned_text:
            return f"No extractable text found for {target_filename}."

        doc = Document(
            text=cleaned_text,
            metadata={
                "file_name": target_filename,
                "page_label": "doc",
            },
        )

        VectorStoreIndex.from_documents(
            [doc],
            storage_context=self.storage_context,
            show_progress=True,
        )

        return f"Successfully ingested document '{target_filename}' into vector store."

    # clause-aware, page-aware ingestion
    # a heading line such as "7. TERMINATION", "7.1 The Tenant shall", "Clause 12 -",
    # "## Deposit" or "SECTION 3"
    _CLAUSE_HEADING = re.compile(
        r"^\s*(?:#{1,6}\s+.+"
        r"|(?:clause|section|article|seksyen|fasal)\s+\d+[\w.]*\b.*"
        r"|\(?\d{1,2}(?:\.\d{1,2}){0,3}\)?[.)]?\s+[A-Z(].*)$",
        re.IGNORECASE,
    )
    _CLAUSE_NUMBER = re.compile(r"(?:clause|section|article|seksyen|fasal)?\s*\(?(\d{1,2}(?:\.\d{1,2}){0,3})", re.IGNORECASE)

    def _split_into_clauses(self, text: str, carry_clause: str = "") -> Tuple[List[Tuple[str, str]], str]:
        """
        Splits page text at clause / heading boundaries so a chunk does not mix the
        end of one clause with the start of another. Returns ([(clause_id, text)], last_clause_id).
        Long sections are further split by LlamaIndex's sentence splitter at index time.
        """
        sections: List[Tuple[str, str]] = []
        current_clause = carry_clause
        buf: List[str] = []

        def flush():
            body = "\n".join(buf).strip()
            if body:
                sections.append((current_clause, body))

        for line in (text or "").splitlines():
            if self._CLAUSE_HEADING.match(line) and len(line.strip()) < 200:
                flush()
                buf = [line]
                m = self._CLAUSE_NUMBER.match(line.strip().lstrip("#").strip())
                current_clause = m.group(1) if m else line.strip().lstrip("#").strip()[:60]
            else:
                buf.append(line)
        flush()

        # merge very small fragments into the previous section to avoid noisy chunks
        merged: List[Tuple[str, str]] = []
        for clause, body in sections:
            if merged and len(body) < 60:
                prev_clause, prev_body = merged[-1]
                merged[-1] = (prev_clause, prev_body + "\n" + body)
            else:
                merged.append((clause, body))
        return merged, current_clause

    def ingest_pages(self, pages: Sequence[Tuple[str, str]], file_name: str) -> str:
        """
        Ingest a document as [(page_label, text), ...]. Each chunk keeps its real
        page number and the clause it belongs to, so citations can point to
        "Page 5, Clause 7.1" instead of a generic label.
        """
        self._ensure_collection()
        target_filename = self._safe_filename(file_name)

        try:
            self.delete_file(target_filename)
        except Exception as e:
            print(f" [VectorStore] Warning: could not pre-delete '{target_filename}': {e}")

        documents: List[Document] = []
        carry = ""
        for page_label, page_text in pages:
            page_text = (page_text or "").strip()
            if not page_text:
                continue
            sections, carry = self._split_into_clauses(page_text, carry_clause=carry)
            for clause, body in sections:
                metadata = {"file_name": target_filename, "page_label": str(page_label)}
                if clause:
                    metadata["clause"] = clause
                documents.append(
                    Document(
                        text=body,
                        metadata=metadata,
                        # keep page/clause out of the embedding text; file_name stays in
                        excluded_embed_metadata_keys=["page_label", "clause"],
                    )
                )

        if not documents:
            return f"No extractable text found for {target_filename}."

        VectorStoreIndex.from_documents(
            documents,
            storage_context=self.storage_context,
            show_progress=True,
        )
        n_pages = len({d.metadata["page_label"] for d in documents})
        return f"Successfully ingested '{target_filename}' ({n_pages} page(s), {len(documents)} section(s))."

    # collection management
    def clear_database(self) -> str:
        try:
            if self.client.collection_exists(self.collection_name):
                self.client.delete_collection(self.collection_name)
            self._ensure_collection()
            return "Database cleared! Please re-ingest your documents."
        except Exception as e:
            print(f" [VectorStore] Clear Database Error: {e}")
            return "Failed to clear database."

    # scroll helpers
    def _scroll_all_points(self, scroll_filter=None, page_size: int = 200):
        """
        Full pagination over the whole collection.
        """
        all_points = []
        next_offset = None

        while True:
            points, next_offset = self.client.scroll(
                collection_name=self.collection_name,
                limit=page_size,
                offset=next_offset,
                with_payload=True,
                with_vectors=False,
                scroll_filter=scroll_filter,
            )

            all_points.extend(points)

            if next_offset is None:
                break

        return all_points

    # listing / fallback chunk access
    def list_ingested_files(self) -> List[str]:
        """
        Full pagination across all points to collect unique filenames.
        """
        try:
            seen_files: Set[str] = set()
            points = self._scroll_all_points(page_size=200)

            for point in points:
                payload = point.payload or {}
                f_name = self._extract_filename_from_payload(payload)
                if f_name:
                    seen_files.add(f_name)

            return sorted(seen_files)
        except Exception as e:
            print(f" [VectorStore] List Files Error: {e}")
            return []

    def get_file_chunks(self, filename: str, limit: int = 200) -> List[str]:
        """
        Returns stored text chunks for a specific file by reading Qdrant payloads.
        Useful as a fallback when SQLite doc_texts is empty.
        """
        target_names = set(self._candidate_filename_values(filename))
        chunks: List[str] = []
        seen_chunks: Set[str] = set()

        try:
            points = self._scroll_all_points(page_size=200)

            for point in points:
                payload = point.payload or {}
                stored_name = self._extract_filename_from_payload(payload)

                if stored_name not in target_names:
                    continue

                chunk_text = self._extract_chunk_text_from_payload(payload)
                if chunk_text and chunk_text not in seen_chunks:
                    seen_chunks.add(chunk_text)
                    chunks.append(chunk_text)

                if len(chunks) >= limit:
                    break

        except Exception as e:
            print(f" [VectorStore] Get File Chunks Error: {e}")

        return chunks[:limit]

    # delete by filename
    def delete_file(self, filename: str) -> bool:
        """
        Deletes all points associated with a specific filename.
        """
        target_values = self._candidate_filename_values(filename)

        try:
            print(f" [VectorStore] Deleting file: {filename}")

            for value in target_values:
                self.client.delete(
                    collection_name=self.collection_name,
                    points_selector=models.FilterSelector(
                        filter=models.Filter(
                            must=[
                                models.FieldCondition(
                                    key="file_name",
                                    match=models.MatchValue(value=value),
                                )
                            ]
                        )
                    ),
                )

                self.client.delete(
                    collection_name=self.collection_name,
                    points_selector=models.FilterSelector(
                        filter=models.Filter(
                            must=[
                                models.FieldCondition(
                                    key="metadata.file_name",
                                    match=models.MatchValue(value=value),
                                )
                            ]
                        )
                    ),
                )

            return True
        except Exception as e:
            print(f" [VectorStore] Delete Error: {e}")
            return False