from __future__ import annotations
from typing import Optional, List, Any, Dict
from pydantic import BaseModel


class EvidenceItem(BaseModel):
    file_name: str
    page_label: Optional[str] = None
    clause: Optional[str] = None
    score: float
    excerpt: str


class ChatSession(BaseModel):
    id: int
    title: Optional[str] = None
    created_at: Optional[str] = None
    pinned: int = 0


class ChatMessage(BaseModel):
    id: Optional[int] = None
    feedback: Optional[int] = None
    grounding_score: Optional[float] = None
    role: str
    content: str
    sources: Optional[List[str]] = None
    confidence: Optional[float] = None
    bleu_score: Optional[float] = None
    evidence: Optional[List[EvidenceItem]] = None
    session_id: Optional[int] = None
    chart_data: Optional[List[Dict[str, Any]]] = None
    timestamp: Optional[str] = None


class ChatQueryResponse(BaseModel):
    session_id: int
    message_id: Optional[int] = None
    grounding_score: Optional[float] = None
    answer: str
    sources: Optional[List[str]] = None
    evidence: Optional[List[EvidenceItem]] = None
    bleu_score: Optional[float] = None
    confidence: Optional[float] = None
    chart_data: Optional[List[Dict[str, Any]]] = None