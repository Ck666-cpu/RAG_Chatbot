from pydantic import BaseModel, Field, EmailStr
from typing import Literal, Any, Dict, Optional


Role = Literal["master", "admin", "staff"]


class UserPublic(BaseModel):
    username: str
    role: Role
    name: str
    email: EmailStr
    created_at: str
    last_login: str | None = None


class LoginRequest(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class AuthResponse(BaseModel):
    access_token: str
    user: UserPublic


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    role: Role = "staff"
    name: str = Field(min_length=2, max_length=64)
    email: EmailStr


class UserUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=64)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class RoleUpdateRequest(BaseModel):
    role: Role


class ChatSessionPublic(BaseModel):
    id: int
    username: str
    title: str
    created_at: str
    pinned: int = 0


class ChatSessionCreateRequest(BaseModel):
    first_user_message: str


class EvidenceItem(BaseModel):
    file_name: str
    page_label: Optional[str] = None
    clause: Optional[str] = None
    score: float
    excerpt: str


class ChatMessagePublic(BaseModel):
    id: int | None = None
    role: Literal["user", "assistant", "system"]
    content: str
    timestamp: str
    sources: list[str] = []
    confidence: float | None = None
    # `bleu_score` is kept for backward compatibility; it is a grounding heuristic,
    # not BLEU. New clients should read `grounding_score`.
    bleu_score: float | None = None
    grounding_score: float | None = None
    evidence: list[EvidenceItem] = []
    feedback: int | None = None  # 1 = helpful, -1 = not helpful, None = no rating


class ChatMessageCreateRequest(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str
    timestamp: str | None = None
    sources: list[str] | None = None
    confidence: float | None = None
    bleu_score: float | None = None
    evidence: list[EvidenceItem] | None = None


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    session_id: int | None = None
    file_filter: str | None = None


class QueryResponse(BaseModel):
    session_id: int
    message_id: int | None = None
    answer: str
    sources: list[str]
    evidence: list[EvidenceItem]
    bleu_score: float
    grounding_score: float | None = None   # None for non-English answers
    confidence: float
    chart_data: list[Dict[str, Any]] | None = None


class FeedbackRequest(BaseModel):
    rating: Literal[1, -1]
    comment: str | None = Field(default=None, max_length=1000)
