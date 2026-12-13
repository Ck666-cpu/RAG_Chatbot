"""Document ingestion (page + clause aware), stored texts, summaries and infographics.

Part of CRAGService (see app/services/crag_service.py); methods use `self`
for helpers defined in the sibling mixins.
"""
from typing import List, Optional
import json
import re
import os
import tempfile
from datetime import datetime
from app.core.config import settings
from app.db.sqlite import db


class DocumentsMixin:
    # document text store
    def _save_doc_text(self, file_name: str, text: str) -> None:
        if not file_name:
            return
        text = (text or "").strip()
        if not text:
            return

        with db() as conn:
            conn.execute(
                """
                INSERT INTO doc_texts(file_name, content_text, updated_at)
                VALUES(?,?,?)
                ON CONFLICT(file_name) DO UPDATE SET
                    content_text=excluded.content_text,
                    updated_at=excluded.updated_at
                """,
                (file_name, text, datetime.now().isoformat()),
            )

    def _load_doc_text(self, file_name: str) -> str:
        with db() as conn:
            row = conn.execute(
                "SELECT content_text FROM doc_texts WHERE file_name=?",
                (file_name,),
            ).fetchone()
            return (row["content_text"] if row and row["content_text"] else "") or ""

    def _delete_doc_text(self, file_name: str) -> None:
        with db() as conn:
            conn.execute("DELETE FROM doc_texts WHERE file_name=?", (file_name,))

    def _run_docling_pages(self, path: str) -> List[tuple]:
        """Extract text and tables as Markdown using Docling, one entry per page when possible."""
        print(f" [Docling] Starting OCR and layout parsing for: {path}")
        try:
            from docling.document_converter import DocumentConverter

            result = DocumentConverter().convert(path)
            document = result.document

            pages: List[tuple] = []
            page_numbers = sorted((getattr(document, "pages", None) or {}).keys())
            for page_no in page_numbers:
                try:
                    md = document.export_to_markdown(page_no=page_no)
                except TypeError:
                    pages = []
                    break  # older docling without per-page export
                if md and md.strip():
                    pages.append((str(page_no), md))

            if not pages:
                markdown_text = document.export_to_markdown()
                if markdown_text and markdown_text.strip():
                    pages = [("doc", markdown_text)]

            if pages:
                print(f" [Docling] Extracted Markdown from {len(pages)} page(s).")
            else:
                print(" [Docling] Extracted text was empty.")
            return pages

        except ImportError:
            print(" [Docling Error] docling is not installed. Please run `pip install docling`.")
            return []
        except Exception as e:
            print(f" [Docling Error] Processing failed: {e}")
            return []

    def _run_docling_ocr(self, path: str) -> str:
        return "\n\n".join(text for _, text in self._run_docling_pages(path))

    def _extract_pages_from_file(self, path: str) -> List[tuple]:
        """Returns [(page_label, text), ...] so chunks keep real page numbers."""
        ext = os.path.splitext(path)[1].lower()

        if ext in [".png", ".jpg", ".jpeg", ".tiff", ".tif"]:
            return self._run_docling_pages(path)

        if ext == ".pdf":
            try:
                from pypdf import PdfReader  # type: ignore

                reader = PdfReader(path)
                pages = [(str(i), page.extract_text() or "") for i, page in enumerate(reader.pages, start=1)]
                total = sum(len(t.strip()) for _, t in pages)

                if total > 150:
                    return pages

                print(" [Extraction] Scanned PDF detected (low text count). Falling back to Docling...")

            except Exception as e:
                print(f" [Extraction Error] PyPDF failed: {e}. Falling back to Docling...")

            return self._run_docling_pages(path)

        if ext == ".docx":
            try:
                import docx  # type: ignore
                d = docx.Document(path)
                return [("doc", "\n".join(p.text for p in d.paragraphs))]
            except Exception:
                pass

        try:
            with open(path, "rb") as f:
                raw = f.read()
            try:
                return [("doc", raw.decode("utf-8", errors="ignore"))]
            except Exception:
                return [("doc", raw.decode("latin-1", errors="ignore"))]
        except Exception:
            return []

    def _extract_text_from_file(self, path: str) -> str:
        return "\n".join(text for _, text in self._extract_pages_from_file(path)).strip()

    def _safe_filename(self, filename: str) -> str:
        base = os.path.basename(filename or "uploaded_file")
        base = base.replace("..", "")
        base = re.sub(r"[^A-Za-z0-9._ -]", "_", base)
        return base[:120]

    def ingest_file(self, filename: str, content: bytes) -> str:
        filename = self._safe_filename(filename)
        suffix = os.path.splitext(filename)[1]

        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        try:
            print(f" [CRAG] Ingesting temp file: {tmp_path}")

            pages = self._extract_pages_from_file(tmp_path)
            full_text = "\n".join(text for _, text in pages).strip()
            self._save_doc_text(filename, full_text)
            result = self.vector_service.ingest_pages(pages, filename)

            return result
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def summarize_document(self, file_name: str, focus: Optional[str] = None, mode: str = "infographic") -> dict:
        file_name = self._safe_filename(file_name)
        doc_text = self._load_doc_text(file_name)

        if not doc_text.strip() and hasattr(self.vector_service, "get_file_chunks"):
            try:
                chunks = self.vector_service.get_file_chunks(file_name)
                if chunks:
                    doc_text = "\n\n".join(chunks)
            except Exception:
                pass

        if not doc_text.strip():
            return {
                "ok": False,
                "error": "No stored text for this document. Re-ingest the file first.",
                "file_name": file_name,
            }

        if len(doc_text) > 20000:
            doc_text = doc_text[:12000] + "\n...\n" + doc_text[-6000:]

        focus = (focus or "").strip()
        focus_line = f"FOCUS TOPICS: {focus}\n" if focus else ""

        if mode == "summary":
            sum_sys = (
                "You are a document analyst. Summarize the provided document clearly and concisely "
                "for a real estate staff member. Use ONLY the document text. No outside knowledge."
            )
            sum_usr = (
                "Write a structured summary with these sections (plain prose, no markdown heading symbols):\n"
                "OVERVIEW: one sentence describing the document.\n"
                "KEY POINTS: up to 6 bullet points of the most important clauses or concepts.\n"
                "IMPORTANT TERMS: up to 6 key terms with brief meanings.\n\n"
                f"{focus_line}"
                f"DOCUMENT TEXT:\n{doc_text}"
            )

            openai_key = getattr(settings, "OPENAI_API_KEY", None) or os.environ.get("OPENAI_API_KEY", "")
            if openai_key:
                try:
                    from openai import OpenAI as _OAI
                    resp = _OAI(api_key=openai_key).chat.completions.create(
                        model="gpt-4o-mini",
                        messages=[
                            {"role": "system", "content": sum_sys},
                            {"role": "user", "content": sum_usr},
                        ],
                        temperature=0.3,
                        max_tokens=900,
                    )
                    text = (resp.choices[0].message.content or "").strip()
                    if text:
                        return {"ok": True, "mode": "summary", "file_name": file_name, "text": text}
                except Exception as gpt_err:
                    print(f" [Summary] GPT failed ({gpt_err}), falling back to local LLM")

            fb_prompt = (
                "Summarize this document concisely. Output format:\n"
                "OVERVIEW: one sentence.\nKEY POINTS: up to 6 bullets.\nIMPORTANT TERMS: up to 6 terms.\n\n"
                f"{focus_line}DOCUMENT TEXT:\n{doc_text}"
            )
            try:
                text = self.llm.complete(fb_prompt).text.strip()
            except Exception:
                text = ""

            return {
                "ok": bool(text),
                "mode": "summary",
                "file_name": file_name,
                "text": text,
                "error": "No content returned" if not text else None,
            }

        sys_msg = (
            "You are a document analyst producing infographic-style JSON for a real estate UI. "
            "Use ONLY the provided document text. No outside knowledge. "
            "Output valid JSON only, no markdown, no commentary."
        )
        usr_msg = (
            "Evaluate the document and choose the best layout for an infographic: 'bullets', 'key_takeaways', or 'comparison'.\n"
            "Output ONLY this JSON structure (no markdown prefix, no comments):\n"
            "{\n"
            '  "title": "string",\n'
            '  "one_liner": "string",\n'
            '  "layout_type": "bullets" | "key_takeaways" | "comparison",\n'
            '  "cards": [{"heading": "string", "bullets": ["string"]}],\n'
            '  "table_data": {"headers": ["string"], "rows": [["string"]]}, \n'
            '  "key_terms": [{"term": "string", "meaning": "string"}],\n'
            '  "quick_faq": [{"q": "string", "a": "string"}]\n'
            "}\n\n"
            f"{focus_line}"
            f"DOCUMENT TEXT:\n{doc_text}"
        )

        openai_key = getattr(settings, "OPENAI_API_KEY", None) or os.environ.get("OPENAI_API_KEY", "")
        if openai_key:
            try:
                from openai import OpenAI as _OAI
                resp = _OAI(api_key=openai_key).chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {"role": "system", "content": sys_msg},
                        {"role": "user", "content": usr_msg},
                    ],
                    temperature=0,
                    max_tokens=1500,
                    response_format={"type": "json_object"},
                )
                obj = json.loads((resp.choices[0].message.content or "").strip())
                return {"ok": True, "mode": "infographic", "file_name": file_name, "infographic": obj}
            except Exception as gpt_err:
                print(f" [Infographic] GPT failed ({gpt_err}), falling back to local LLM")

        fb_prompt = (
            f"--- DOCUMENT CONTENT ---\n{doc_text}\n--- END DOCUMENT ---\n\n"
            "INSTRUCTION: Evaluate the document above and choose the best layout for an infographic: 'bullets', 'key_takeaways', or 'comparison'.\n"
            "Output ONLY valid JSON (no explanation, no markdown prefix).\n"
            "JSON STRUCTURE:\n"
            "{\n"
            '  "title": "string",\n'
            '  "one_liner": "string",\n'
            '  "layout_type": "bullets" | "key_takeaways" | "comparison",\n'
            '  "cards": [{"heading": "string", "bullets": ["string"]}],\n'
            '  "table_data": {"headers": ["string"], "rows": [["string"]]}, \n'
            '  "key_terms": [{"term": "string", "meaning": "string"}],\n'
            '  "quick_faq": [{"q": "string", "a": "string"}]\n'
            "}\n\n"
            "JSON RESPONSE:\n{"
        )
        try:
            raw_response = self.llm.complete(fb_prompt).text.strip()
            raw = "{" + raw_response
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            obj = json.loads(m.group(0) if m else raw)
            return {"ok": True, "mode": "infographic", "file_name": file_name, "infographic": obj}
        except Exception as e:
            return {
                "ok": False,
                "mode": "infographic",
                "file_name": file_name,
                "error": f"JSON Parse Failure: {str(e)}",
                "infographic_raw": raw if 'raw' in locals() else (raw_response if 'raw_response' in locals() else None)
            }

    def list_documents(self) -> List[str]:
        return self.vector_service.list_ingested_files()

    def delete_document(self, filename: str) -> bool:
        filename = self._safe_filename(filename)
        ok = self.vector_service.delete_file(filename)
        if ok:
            self._delete_doc_text(filename)
        return ok
