from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from fastapi.responses import StreamingResponse
import json
import os
import requests

from app.models.schemas import QueryRequest, QueryResponse
from app.services.chart_service import ChartService
from app.db.repositories.chat import ChatRepository
from app.db.repositories.docs import DocsRepository
from app.core.deps import get_current_user, check_permission, get_crag_service
from app.core.config import settings

router = APIRouter()

ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".txt", ".docx", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}
MAX_UPLOAD_BYTES = 50 * 1024 * 1024


# shared helpers for /query and /query_stream
def _check_crash_test(question: str) -> None:
    # deliberate crash hook for demonstrating System Logs; disabled unless DEBUG=true
    if settings.DEBUG and question.strip() == "CRASH_TEST":
        raise Exception("This is a deliberate crash triggered for the System Logs!")


def _accessible_files(service, current: dict) -> List[str]:
    return DocsRepository().get_accessible_files(
        username=current["username"],
        role=current["role"],
        all_files=service.list_documents(),
    )


def _require_file_access(file_filter: Optional[str], accessible: List[str]) -> None:
    if file_filter and file_filter not in accessible:
        raise HTTPException(status_code=403, detail="You do not have access to this document.")


def _load_history(repo: ChatRepository, session_id: Optional[int], username: str) -> tuple[List[str], dict]:
    """Returns (history lines, session_state) after checking the session belongs to the caller."""
    if session_id is None:
        return [], {}
    if not repo.session_belongs_to_user(session_id, username):
        raise HTTPException(status_code=404, detail="Session not found.")

    raw_msgs = repo.get_messages(session_id)
    # cap the history sent to the model: phi3 has a small context window
    max_msgs = max(settings.MAX_HISTORY_TURNS, 1) * 2
    history = [f"{m['role'].capitalize()}: {m['content']}" for m in raw_msgs[-max_msgs:]]
    return history, repo.get_session_state(session_id)


def _is_refusal(service, text: str) -> bool:
    # the fixed "no information" / "out of scope" replies, in any supported language
    return service.is_refusal(text)


class VisualizeRequest(BaseModel):
    text: str
    hint: str = "visualize this data as a chart"


class AccessUpdateRequest(BaseModel):
    usernames: list[str]


class FollowupsRequest(BaseModel):
    message_id: int


class DocSummaryRequest(BaseModel):
    file_name: str
    focus: Optional[str] = None
    mode: str = "infographic"


@router.post("/visualize")
def visualize(payload: VisualizeRequest, current=Depends(get_current_user), _=Depends(check_permission)):
    svc = ChartService()
    if not svc.enabled:
        raise HTTPException(status_code=503, detail="Chart service not configured.")

    result_dict = svc.extract_chart_data(payload.text, payload.hint)
    if not result_dict or not result_dict.get("data"):
        raise HTTPException(status_code=422, detail="No chartable numerical data found in this response.")

    return {
        "chart_data": result_dict["data"],
        "summary": result_dict["summary"],
    }


@router.post("/query", response_model=QueryResponse)
def query(
    payload: QueryRequest,
    current=Depends(get_current_user),
    service=Depends(get_crag_service),
    _=Depends(check_permission),
) -> QueryResponse:
    _check_crash_test(payload.question)

    repo = ChatRepository()
    history_messages, session_state = _load_history(repo, payload.session_id, current["username"])
    accessible_files = _accessible_files(service, current)
    _require_file_access(payload.file_filter, accessible_files)

    result_dict = service.generate_response(
        query=payload.question,
        history=history_messages,
        user_context={
            "username": current["username"],
            "role": current["role"],
            "session_state": session_state,
            "accessible_files": accessible_files,
            "file_filter": payload.file_filter,
        },
    )

    answer_text = result_dict.get("answer", "")
    sources_list = result_dict.get("sources", [])
    evidence = result_dict.get("evidence", [])
    grounding = None if result_dict.get("language", "en") != "en" else float(result_dict.get("bleu_score", 0.0) or 0.0)
    chart_data = result_dict.get("chart_data", None)
    confidence = result_dict.get("confidence", 0.0)
    session_updates = dict(result_dict.get("session_updates") or {})

    session_id = payload.session_id
    if session_id is None:
        session_id = repo.create_session(current["username"], payload.question).id

    repo.append_message(session_id, {"role": "user", "content": payload.question})
    saved = repo.append_message(
        session_id,
        {
            "role": "assistant",
            "content": answer_text,
            "sources": sources_list,
            "confidence": confidence,
            "bleu_score": grounding,
            "evidence": evidence,
        },
    )
    if session_updates and (not _is_refusal(service, answer_text) or session_updates.get("user_name") or session_updates.get("last_user_query")):
        repo.patch_session_state(session_id, session_updates)

    return QueryResponse(
        session_id=session_id,
        message_id=saved.get("id"),
        answer=answer_text,
        sources=sources_list,
        evidence=evidence,
        bleu_score=grounding or 0.0,
        grounding_score=grounding,
        confidence=confidence,
        chart_data=chart_data,
    )


@router.post("/ingest")
def ingest_document(
    file: UploadFile = File(...),
    current=Depends(get_current_user),
    service=Depends(get_crag_service),
    _=Depends(check_permission),
):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(status_code=415, detail=f"Unsupported file type '{ext}'.")
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than 50 MB.")
    try:
        res = service.ingest_file(filename=file.filename, content=content)
        return {"message": res, "filename": file.filename}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {e}")


@router.get("/documents")
def list_documents(
    current=Depends(get_current_user),
    service=Depends(get_crag_service),
    _=Depends(check_permission),
):
    return {"files": service.list_documents()}


@router.get("/documents/my")
def list_my_documents(
    current=Depends(get_current_user),
    service=Depends(get_crag_service),
    _=Depends(check_permission),
):
    all_files = service.list_documents()
    accessible = DocsRepository().get_accessible_files(
        username=current["username"],
        role=current["role"],
        all_files=all_files,
    )
    return {"files": accessible}


MAX_DOCUMENT_TEXT_CHARS = 1_500_000


@router.get("/documents/{filename}/text")
def get_document_text(
    filename: str,
    current=Depends(get_current_user),
    service=Depends(get_crag_service),
    _=Depends(check_permission),
) -> dict:
    """Full extracted text of a document the caller may read (for the citation viewer)."""
    if filename not in _accessible_files(service, current):
        raise HTTPException(status_code=404, detail="Document not found.")
    text = service._load_doc_text(filename) or ""
    if not text:
        # older ingests may have no stored text: rebuild it from the indexed chunks
        text = "\n\n".join(service.vector_service.get_file_chunks(filename, limit=2000))
    truncated = len(text) > MAX_DOCUMENT_TEXT_CHARS
    return {"file_name": filename, "text": text[:MAX_DOCUMENT_TEXT_CHARS], "truncated": truncated}


@router.get("/documents/{filename}/access")
def get_document_access(
    filename: str,
    current=Depends(get_current_user),
    _=Depends(check_permission),
):
    if current["role"] not in ("admin", "master"):
        raise HTTPException(status_code=403, detail="Forbidden.")
    usernames = DocsRepository().get_access(filename)
    return {"file_name": filename, "usernames": usernames}


@router.put("/documents/{filename}/access")
def set_document_access(
    filename: str,
    payload: AccessUpdateRequest,
    current=Depends(get_current_user),
    _=Depends(check_permission),
):
    if current["role"] not in ("admin", "master"):
        raise HTTPException(status_code=403, detail="Forbidden.")
    DocsRepository().set_access(filename, payload.usernames)
    return {"file_name": filename, "usernames": payload.usernames}


@router.delete("/documents/{filename}")
def delete_document(
    filename: str,
    current=Depends(get_current_user),
    service=Depends(get_crag_service),
    _=Depends(check_permission),
):
    success = service.delete_document(filename)
    if not success:
        raise HTTPException(status_code=404, detail="File not found or deletion failed.")
    return {"message": f"Deleted {filename}"}


def sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def ollama_stream_chat(
    model: str,
    messages: list[dict],
    base_url: Optional[str] = None,
):
    url = f"{(base_url or settings.OLLAMA_BASE_URL).rstrip('/')}/api/chat"

    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "options": {
            "temperature": 0.1,
            "num_predict": 700,
            "num_ctx": settings.LLM_NUM_CTX,
            "stop": [
                "<|end|>",
                "<|user|>",
                "<|assistant|>",
                "---------------------",
            ],
        },
    }

    with requests.post(url, json=payload, stream=True, timeout=600) as r:
        r.raise_for_status()
        for line in r.iter_lines(decode_unicode=True):
            if not line:
                continue
            data = json.loads(line)
            msg = data.get("message") or {}
            chunk = msg.get("content", "")
            if chunk:
                yield chunk
            if data.get("done"):
                break


@router.post("/query_stream")
def query_stream(
    payload: QueryRequest,
    current=Depends(get_current_user),
    service=Depends(get_crag_service),
    _=Depends(check_permission),
):
    _check_crash_test(payload.question)

    repo = ChatRepository()
    # ownership + access checks happen before the stream starts so they return real 4xx codes
    history_messages, _session_state = _load_history(repo, payload.session_id, current["username"])
    accessible_files = _accessible_files(service, current)
    _require_file_access(payload.file_filter, accessible_files)
    file_filter = payload.file_filter

    def event_gen():
        yield ": connected\n\n"
        yield sse({"type": "status", "stage": "started", "message": "Thinking..."})

        session_id = payload.session_id
        if session_id is None:
            session_id = repo.create_session(current["username"], payload.question).id

        extracted = service.extract_user_name(payload.question)
        if extracted:
            repo.patch_session_state(session_id, {"user_name": extracted})

        yield sse({"type": "status", "stage": "retrieving", "message": "Retrieving relevant documents..."})
        plan = service.build_rag_plan(
            query=payload.question,
            history=history_messages,
            session_state=repo.get_session_state(session_id),
            file_filter=file_filter,
            accessible_files=accessible_files,
        )

        intent = plan.get("intent", "UNKNOWN")
        prompt = plan.get("prompt", payload.question)
        direct_answer = plan.get("direct_answer")
        sources_list = plan.get("sources", [])
        evidence = plan.get("evidence", [])
        confidence = float(plan.get("confidence", 0.0) or 0.0)
        chart_data = plan.get("chart_data", None)
        session_updates = dict(plan.get("session_updates") or {})

        yield sse({"type": "status", "stage": "classified", "message": f"Intent: {intent}"})
        yield sse({"type": "status", "stage": "generating", "message": "Generating answer..."})

        running = ""
        try:
            if direct_answer is not None:
                running = service._enforce_safe_output(str(direct_answer))
                yield sse({"type": "delta", "text": running})
            else:
                for chunk in ollama_stream_chat(settings.LLM_MODEL, [{"role": "user", "content": prompt}]):
                    running += chunk
                    yield sse({"type": "delta", "text": chunk})
                running = service._enforce_safe_output(running)
        except GeneratorExit:
            # client pressed "stop" / closed the connection: persist nothing half-written
            return
        except Exception as e:
            yield sse({"type": "error", "message": f"Generation failed: {e}"})
            return

        refusal = _is_refusal(service, running)
        language = plan.get("language", "en")
        running = service.localize_reply(running, language)
        # the grounding score compares answer words with the (English) excerpts, so it
        # is only meaningful for English answers
        if evidence and not refusal and language == "en":
            grounding = service._compute_grounding_score(running, evidence, payload.question)
        else:
            grounding = None

        repo.append_message(session_id, {"role": "user", "content": payload.question})
        saved = repo.append_message(
            session_id,
            {
                "role": "assistant",
                "content": running,
                "sources": sources_list if not refusal else [],
                "confidence": confidence,
                "bleu_score": grounding,
                "evidence": evidence,
            },
        )

        if not refusal:
            session_updates["last_intent"] = intent
        if direct_answer is None and running and not refusal:
            resolved_query = plan.get("resolved_query") or payload.question
            session_updates.update(
                service._build_session_state_updates(
                    raw_query=payload.question,
                    resolved_query=resolved_query,
                    answer_text=running,
                    task_type=service._detect_task_type(resolved_query, file_filter=file_filter),
                    file_filter=file_filter,
                    evidence=evidence,
                )
            )
        elif direct_answer is not None and running and not refusal:
            session_updates["last_answer_summary"] = service._sanitize_answer_text(running)[:500]
        if session_updates and (not refusal or session_updates.get("user_name") or session_updates.get("last_user_query")):
            repo.patch_session_state(session_id, session_updates)

        yield sse(
            {
                "type": "final",
                "session_id": session_id,
                "message_id": saved.get("id"),
                "answer": running,
                "refused": refusal,
                "language": language,
                "sources": sources_list if not refusal else [],
                "evidence": evidence,
                "bleu_score": grounding,
                "grounding_score": grounding,
                "confidence": confidence,
                "chart_data": chart_data,
            }
        )

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/followups")
def followups(
    payload: FollowupsRequest,
    current=Depends(get_current_user),
    service=Depends(get_crag_service),
    _=Depends(check_permission),
) -> dict:
    """Up to three follow-up questions the cited excerpts can answer. Called after an answer is shown."""
    if not settings.SUGGEST_FOLLOWUPS:
        return {"suggestions": []}
    item = ChatRepository().get_answer_with_question(payload.message_id, current["username"])
    if item is None:
        raise HTTPException(status_code=404, detail="Message not found.")
    language = service.detect_language(item["question"])
    return {"suggestions": service.suggest_followups(item["question"], item["content"], item["evidence"], language=language)}


@router.post("/document_summary")
def document_summary(
    payload: DocSummaryRequest,
    current=Depends(get_current_user),
    service=Depends(get_crag_service),
    _=Depends(check_permission),
):
    all_files = service.list_documents()
    accessible_files = DocsRepository().get_accessible_files(
        username=current["username"],
        role=current["role"],
        all_files=all_files,
    )

    if payload.file_name not in accessible_files:
        raise HTTPException(status_code=403, detail="You do not have access to this document.")

    return service.summarize_document(
        file_name=payload.file_name,
        focus=payload.focus,
        mode=payload.mode,
    )