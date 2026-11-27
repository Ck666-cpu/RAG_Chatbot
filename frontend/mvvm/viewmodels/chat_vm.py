from typing import List, Optional
from mvvm.services.api_client import ApiClient
from mvvm.models import ChatSession, ChatMessage, ChatQueryResponse

class ChatViewModel:
    def __init__(self, api: ApiClient):
        self.api = api

    def list_sessions(self) -> List[ChatSession]:
        """Fetch all chat sessions for the current user."""
        data = self.api.get("/chat/sessions/")
        return [ChatSession(**item) for item in data]

    def get_messages(self, session_id: int) -> List[ChatMessage]:
        """Fetch message history for a specific session."""
        data = self.api.get(f"/chat/sessions/{session_id}/messages")
        return [ChatMessage(**item) for item in data]

    def clear_sessions(self) -> bool:
        """Clear all sessions for the user."""
        self.api.delete("/chat/sessions")
        return True

    def delete_session(self, session_id: int) -> bool:
        """Delete a single session."""
        self.api.delete(f"/chat/sessions/{session_id}")
        return True

    def pin_session(self, session_id: int, pinned: bool) -> bool:
        """Pin or unpin a session."""
        self.api.put(f"/chat/sessions/{session_id}/pin", {"pinned": pinned})
        return True

    def rename_session(self, session_id: int, title: str) -> bool:
        """Rename a specific session."""
        self.api.put(f"/chat/sessions/{session_id}/title", {"title": title})
        return True

    def query(self, question: str, session_id: Optional[int], file_filter: Optional[str] = None) -> ChatQueryResponse:
        """Send a question to the CRAG engine."""
        payload = {"question": question, "session_id": session_id, "file_filter": file_filter}
        data = self.api.post("/crag/query", payload)
        return ChatQueryResponse(**data)

    def ingest_document(self, file_obj) -> str:
        """Upload a file for ingestion."""
        files = {"file": (file_obj.name, file_obj, file_obj.type)}
        data = self.api.post_file("/crag/ingest", files)
        return data.get("message", "Ingested successfully.")

    def query_stream(self, question: str, session_id: Optional[int], file_filter: Optional[str] = None):
        payload = {"question": question, "session_id": session_id, "file_filter": file_filter}
        return self.api.post_stream("/crag/query_stream", payload)

    def send_feedback(self, message_id: int, rating: int, comment: Optional[str] = None) -> bool:
        """Rate an assistant answer: 1 = helpful, -1 = not helpful."""
        self.api.post(f"/chat/messages/{message_id}/feedback", {"rating": rating, "comment": comment})
        return True

    @staticmethod
    def export_markdown(title: str, messages: List[ChatMessage]) -> str:
        """Render a conversation, with its sources, as a Markdown document."""
        lines = [f"# {title or 'Chat export'}", ""]
        for m in messages:
            who = "You" if m.role == "user" else "Assistant"
            ts = f" _{m.timestamp}_" if m.timestamp else ""
            lines.append(f"### {who}{ts}")
            lines.append("")
            lines.append(m.content or "")
            lines.append("")
            if m.role == "assistant" and m.evidence:
                lines.append("**Sources**")
                lines.append("")
                for ev in m.evidence:
                    loc = f"page {ev.page_label}" if ev.page_label and ev.page_label != "doc" else ""
                    if ev.clause:
                        loc = (loc + ", " if loc else "") + f"clause {ev.clause}"
                    lines.append(f"- {ev.file_name}" + (f" ({loc})" if loc else ""))
                    excerpt = (ev.excerpt or "").strip().replace("\n", " ")
                    if excerpt:
                        lines.append(f"  > {excerpt[:300]}")
                lines.append("")
        return "\n".join(lines)
