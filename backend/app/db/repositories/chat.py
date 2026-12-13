from dataclasses import dataclass
from datetime import datetime
import json
from typing import Any, Dict

from app.db.sqlite import db


@dataclass
class ChatSession:
    id: int
    username: str
    title: str
    created_at: str
    pinned: int = 0


class ChatRepository:
    def list_sessions(self, username: str) -> list[dict]:
        with db() as conn:
            rows = conn.execute(
                """
                SELECT id, username, title, created_at, pinned
                FROM chat_sessions
                WHERE username=?
                ORDER BY pinned DESC, id DESC
                """,
                (username,),
            ).fetchall()
            return [dict(r) for r in rows]

    def create_session(self, username: str, first_user_message: str) -> ChatSession:
        title = (
            (first_user_message[:40] + "...")
            if len(first_user_message) > 40
            else first_user_message
        )
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M")

        with db() as conn:
            cur = conn.execute(
                """
                INSERT INTO chat_sessions (username, title, created_at, pinned, state_json)
                VALUES (?, ?, ?, 0, ?)
                """,
                (username, title, created_at, json.dumps({}, ensure_ascii=False)),
            )
            sid = cur.lastrowid

        return ChatSession(
            id=sid,
            username=username,
            title=title,
            created_at=created_at,
            pinned=0,
        )

    def session_belongs_to_user(self, session_id: int, username: str) -> bool:
        with db() as conn:
            row = conn.execute(
                "SELECT 1 FROM chat_sessions WHERE id=? AND username=?",
                (session_id, username),
            ).fetchone()
            return row is not None

    def get_messages(self, session_id: int) -> list[dict]:
        with db() as conn:
            rows = conn.execute(
                """
                SELECT m.id, m.role, m.content, m.timestamp, m.sources, m.confidence,
                       m.bleu_score, m.evidence, f.rating AS feedback
                FROM chat_messages m
                LEFT JOIN message_feedback f ON f.message_id = m.id
                WHERE m.session_id=?
                ORDER BY m.id ASC
                """,
                (session_id,),
            ).fetchall()

            out: list[dict] = []
            for r in rows:
                item = dict(r)

                if item.get("sources"):
                    try:
                        item["sources"] = json.loads(item["sources"])
                    except Exception:
                        item["sources"] = [item["sources"]]
                else:
                    item["sources"] = []

                if item.get("evidence"):
                    try:
                        item["evidence"] = json.loads(item["evidence"])
                    except Exception:
                        item["evidence"] = []
                else:
                    item["evidence"] = []

                item["grounding_score"] = item.get("bleu_score")   # None: not computed (non-English answer)
                if item.get("bleu_score") is None:
                    item["bleu_score"] = 0.0

                out.append(item)

            return out

    def append_message(self, session_id: int, payload: dict) -> dict:
        role = payload["role"]
        content = payload["content"]
        ts = payload.get("timestamp") or datetime.now().isoformat()
        sources = payload.get("sources")
        confidence = payload.get("confidence")
        bleu_score = payload.get("bleu_score")
        evidence = payload.get("evidence")

        sources_json = (
            json.dumps(sources, ensure_ascii=False)
            if isinstance(sources, list)
            else (json.dumps([sources], ensure_ascii=False) if sources else None)
        )

        evidence_json = (
            json.dumps(evidence, ensure_ascii=False)
            if isinstance(evidence, list)
            else None
        )

        with db() as conn:
            conn.execute(
                """
                INSERT INTO chat_messages
                (session_id, role, content, timestamp, sources, confidence, bleu_score, evidence)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, role, content, ts, sources_json, confidence, bleu_score, evidence_json),
            )
            msg_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

        return {
            "id": msg_id,
            "role": role,
            "content": content,
            "timestamp": ts,
            "sources": sources or [],
            "confidence": confidence,
            "bleu_score": bleu_score if bleu_score is not None else 0.0,
            "grounding_score": bleu_score if bleu_score is not None else 0.0,
            "evidence": evidence or [],
        }

    def get_answer_with_question(self, message_id: int, username: str) -> dict | None:
        """An assistant message the user owns, with the user question just before it."""
        with db() as conn:
            row = conn.execute(
                """
                SELECT m.id, m.session_id, m.content, m.evidence
                FROM chat_messages m
                JOIN chat_sessions s ON s.id = m.session_id
                WHERE m.id=? AND s.username=? AND m.role='assistant'
                """,
                (message_id, username),
            ).fetchone()
            if not row:
                return None
            question = conn.execute(
                "SELECT content FROM chat_messages WHERE session_id=? AND id<? AND role='user' ORDER BY id DESC LIMIT 1",
                (row["session_id"], message_id),
            ).fetchone()
        try:
            evidence = json.loads(row["evidence"]) if row["evidence"] else []
        except Exception:
            evidence = []
        return {
            "content": row["content"],
            "evidence": evidence if isinstance(evidence, list) else [],
            "question": question["content"] if question else "",
        }

    # answer feedback
    def set_feedback(self, message_id: int, username: str, rating: int, comment: str | None = None) -> bool:
        """Stores a thumbs up/down for an assistant message the user owns."""
        with db() as conn:
            row = conn.execute(
                """
                SELECT 1 FROM chat_messages m
                JOIN chat_sessions s ON s.id = m.session_id
                WHERE m.id=? AND s.username=? AND m.role='assistant'
                """,
                (message_id, username),
            ).fetchone()
            if not row:
                return False
            conn.execute(
                """
                INSERT INTO message_feedback (message_id, username, rating, comment, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(message_id) DO UPDATE SET
                    rating=excluded.rating,
                    comment=excluded.comment,
                    created_at=excluded.created_at
                """,
                (message_id, username, int(rating), comment, datetime.now().isoformat()),
            )
            return True

    def feedback_summary(self) -> dict:
        with db() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COALESCE(SUM(CASE WHEN rating = 1 THEN 1 ELSE 0 END), 0) AS helpful,
                    COALESCE(SUM(CASE WHEN rating = -1 THEN 1 ELSE 0 END), 0) AS not_helpful
                FROM message_feedback
                """
            ).fetchone()
            recent = conn.execute(
                """
                SELECT f.message_id, f.username, f.rating, f.comment, f.created_at, m.content
                FROM message_feedback f
                JOIN chat_messages m ON m.id = f.message_id
                WHERE f.rating = -1
                ORDER BY f.created_at DESC
                LIMIT 20
                """
            ).fetchall()
        total = row["total"] or 0
        return {
            "total": total,
            "helpful": row["helpful"],
            "not_helpful": row["not_helpful"],
            "helpful_rate": round(row["helpful"] / total, 4) if total else None,
            "recent_negative": [dict(r) for r in recent],
        }

    def clear_sessions(self, username: str) -> None:
        with db() as conn:
            conn.execute("DELETE FROM chat_sessions WHERE username=?", (username,))

    def rename_session(self, session_id: int, username: str, title: str) -> bool:
        with db() as conn:
            cur = conn.execute(
                "UPDATE chat_sessions SET title=? WHERE id=? AND username=?",
                (title, session_id, username),
            )
            return cur.rowcount > 0

    def delete_session(self, session_id: int, username: str) -> bool:
        with db() as conn:
            row = conn.execute(
                "SELECT 1 FROM chat_sessions WHERE id=? AND username=?",
                (session_id, username),
            ).fetchone()
            if not row:
                return False

            conn.execute("DELETE FROM chat_sessions WHERE id=?", (session_id,))
            return True

    def pin_session(self, session_id: int, username: str, pinned: bool) -> bool:
        with db() as conn:
            row = conn.execute(
                "SELECT 1 FROM chat_sessions WHERE id=? AND username=?",
                (session_id, username),
            ).fetchone()
            if not row:
                return False

            conn.execute(
                "UPDATE chat_sessions SET pinned=? WHERE id=?",
                (1 if pinned else 0, session_id),
            )
            return True

    def get_session_state(self, session_id: int) -> dict:
        with db() as conn:
            row = conn.execute(
                "SELECT state_json FROM chat_sessions WHERE id=?",
                (session_id,),
            ).fetchone()

            if not row:
                return {}

            raw = row["state_json"]
            if not raw:
                return {}

            try:
                return json.loads(raw)
            except Exception:
                return {}

    def set_session_state(self, session_id: int, state: Dict[str, Any]) -> None:
        state_json = json.dumps(state, ensure_ascii=False)
        with db() as conn:
            conn.execute(
                "UPDATE chat_sessions SET state_json=? WHERE id=?",
                (state_json, session_id),
            )

    def patch_session_state(self, session_id: int, updates: Dict[str, Any]) -> Dict[str, Any]:
        state = self.get_session_state(session_id)
        state.update(updates)
        self.set_session_state(session_id, state)
        return state

    def update_session_state(self, session_id: int, patch: dict) -> None:
        state = self.get_session_state(session_id)
        if not isinstance(state, dict):
            state = {}

        for k, v in (patch or {}).items():
            state[k] = v

        with db() as conn:
            conn.execute(
                "UPDATE chat_sessions SET state_json=? WHERE id=?",
                (json.dumps(state, ensure_ascii=False), session_id),
            )