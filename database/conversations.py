"""SQLite persistence repository for multi-turn agent conversations."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config import DB_PATH, DEFAULT_USER_ID
from database.db import db_session, init_db
from utils.helpers import generate_id, safe_json_dumps, utc_now_iso
from utils.logger import redact_secrets


class ConversationRepository:
    """Stores, searches, restores, and updates conversations and messages in SQLite."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        init_db(self.db_path)

    def create_conversation(
        self,
        user_id: str = DEFAULT_USER_ID,
        title: str = "New Conversation",
    ) -> dict[str, Any]:
        cid = generate_id("conv")
        now = utc_now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO conversations (
                    conversation_id, user_id, title, status, attached_file_path,
                    combined_instructions, pending_clarification_json,
                    last_job_id, last_task_id, created_at, updated_at
                ) VALUES (?, ?, ?, 'ACTIVE', NULL, '', '{}', NULL, NULL, ?, ?)
                """,
                (cid, user_id, redact_secrets(title), now, now),
            )
        return self.get_conversation(cid)  # type: ignore[return-value]

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM conversations WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
        return self._deserialize_conv(dict(row)) if row else None

    def list_conversations(
        self,
        user_id: str = DEFAULT_USER_ID,
        search_query: str = "",
        limit: int = 40,
    ) -> list[dict[str, Any]]:
        q = (search_query or "").strip().lower()
        with db_session(self.db_path) as conn:
            if q:
                like_q = f"%{q}%"
                rows = conn.execute(
                    """
                    SELECT DISTINCT c.*
                    FROM conversations c
                    LEFT JOIN conversation_messages m ON c.conversation_id = m.conversation_id
                    WHERE c.user_id = ?
                      AND (LOWER(c.title) LIKE ? OR LOWER(COALESCE(m.content, '')) LIKE ?)
                    ORDER BY c.updated_at DESC, c.rowid DESC
                    LIMIT ?
                    """,
                    (user_id, like_q, like_q, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM conversations
                    WHERE user_id = ?
                    ORDER BY updated_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (user_id, limit),
                ).fetchall()
        return [self._deserialize_conv(dict(r)) for r in rows]

    def update_conversation(
        self,
        conversation_id: str,
        *,
        title: str | None = None,
        status: str | None = None,
        attached_file_path: str | None = None,
        clear_attached_file: bool = False,
        combined_instructions: str | None = None,
        pending_clarification: dict[str, Any] | None = None,
        last_job_id: str | None = None,
        last_task_id: str | None = None,
    ) -> None:
        existing = self.get_conversation(conversation_id)
        if not existing:
            return
        now = utc_now_iso()
        new_title = redact_secrets(title) if title is not None else existing["title"]
        new_status = status if status is not None else existing["status"]
        if clear_attached_file:
            new_file = None
        elif attached_file_path is not None:
            new_file = attached_file_path
        else:
            new_file = existing["attached_file_path"]
        new_combined = (
            redact_secrets(combined_instructions)
            if combined_instructions is not None
            else (existing["combined_instructions"] or "")
        )
        new_clar = (
            pending_clarification
            if pending_clarification is not None
            else existing["pending_clarification"]
        )
        new_job = last_job_id if last_job_id is not None else existing["last_job_id"]
        new_task = last_task_id if last_task_id is not None else existing["last_task_id"]

        with db_session(self.db_path) as conn:
            conn.execute(
                """
                UPDATE conversations
                SET title = ?, status = ?, attached_file_path = ?,
                    combined_instructions = ?, pending_clarification_json = ?,
                    last_job_id = ?, last_task_id = ?, updated_at = ?
                WHERE conversation_id = ?
                """,
                (
                    new_title,
                    new_status,
                    new_file,
                    new_combined,
                    safe_json_dumps(new_clar),
                    new_job,
                    new_task,
                    now,
                    conversation_id,
                ),
            )

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        message_type: str = "text",
        attachments: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        mid = generate_id("msg")
        now = utc_now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO conversation_messages (
                    message_id, conversation_id, role, content, message_type,
                    attachments_json, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mid,
                    conversation_id,
                    role,
                    redact_secrets(content),
                    message_type,
                    safe_json_dumps(attachments or []),
                    safe_json_dumps(metadata or {}),
                    now,
                ),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE conversation_id = ?",
                (now, conversation_id),
            )
        return {
            "message_id": mid,
            "conversation_id": conversation_id,
            "role": role,
            "content": redact_secrets(content),
            "message_type": message_type,
            "attachments": attachments or [],
            "metadata": metadata or {},
            "created_at": now,
        }

    def list_messages(self, conversation_id: str) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM conversation_messages
                WHERE conversation_id = ?
                ORDER BY created_at ASC, rowid ASC
                """,
                (conversation_id,),
            ).fetchall()
        return [self._deserialize_msg(dict(r)) for r in rows]

    @staticmethod
    def _deserialize_conv(item: dict[str, Any]) -> dict[str, Any]:
        try:
            item["pending_clarification"] = json.loads(
                item.get("pending_clarification_json") or "{}"
            )
        except Exception:
            item["pending_clarification"] = {}
        return item

    @staticmethod
    def _deserialize_msg(item: dict[str, Any]) -> dict[str, Any]:
        try:
            item["attachments"] = json.loads(item.get("attachments_json") or "[]")
        except Exception:
            item["attachments"] = []
        try:
            item["metadata"] = json.loads(item.get("metadata_json") or "{}")
        except Exception:
            item["metadata"] = {}
        return item
