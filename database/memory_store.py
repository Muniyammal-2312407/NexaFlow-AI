"""SQLite-backed user-scoped persistent memory for TaskPilot AI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config import DB_PATH, DEFAULT_USER_ID
from database.db import db_session, init_db
from utils.helpers import safe_json_dumps, utc_now_iso
from utils.logger import redact_secrets


class PersistentMemoryStore:
    """Persists tasks, outcomes, preferences, and tool frequencies across sessions."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        init_db(self.db_path)

    @staticmethod
    def _sanitize_value(val: Any) -> str:
        raw = val if isinstance(val, str) else safe_json_dumps(val)
        return redact_secrets(raw)

    def record_task_outcome(
        self,
        task_id: str,
        user_request: str,
        tools_used: list[str],
        status: str,
        summary: str,
        user_id: str = DEFAULT_USER_ID,
    ) -> None:
        """Persist a completed or updated task outcome in long-term user memory."""
        now = utc_now_iso()
        payload = {
            "task_id": task_id,
            "user_request": redact_secrets(user_request),
            "tools_used": tools_used,
            "status": status,
            "summary": redact_secrets(summary[:1200]),
            "recorded_at": now,
        }
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO agent_memory (user_id, memory_type, memory_key, memory_value, frequency, created_at, updated_at)
                VALUES (?, 'task_outcome', ?, ?, 1, ?, ?)
                ON CONFLICT(user_id, memory_type, memory_key) DO UPDATE SET
                    memory_value = excluded.memory_value,
                    updated_at = excluded.updated_at
                """,
                (user_id, task_id, safe_json_dumps(payload), now, now),
            )
        for tool in tools_used:
            self.increment_tool_usage(tool_name=tool, user_id=user_id)

    def increment_tool_usage(
        self,
        tool_name: str,
        user_id: str = DEFAULT_USER_ID,
    ) -> None:
        """Track frequently used tools/operations per user."""
        now = utc_now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO agent_memory (user_id, memory_type, memory_key, memory_value, frequency, created_at, updated_at)
                VALUES (?, 'tool_usage', ?, ?, 1, ?, ?)
                ON CONFLICT(user_id, memory_type, memory_key) DO UPDATE SET
                    frequency = agent_memory.frequency + 1,
                    memory_value = CAST(agent_memory.frequency + 1 AS TEXT),
                    updated_at = excluded.updated_at
                """,
                (user_id, tool_name, "1", now, now),
            )

    def set_preference(
        self,
        key: str,
        value: Any,
        user_id: str = DEFAULT_USER_ID,
    ) -> None:
        """Store a user-approved workflow preference (never secrets/API keys)."""
        lower_key = key.lower()
        if any(s in lower_key for s in ("api_key", "password", "secret", "token")):
            raise ValueError("Sensitive credentials cannot be stored in agent memory.")
        now = utc_now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO agent_memory (user_id, memory_type, memory_key, memory_value, frequency, created_at, updated_at)
                VALUES (?, 'preference', ?, ?, 1, ?, ?)
                ON CONFLICT(user_id, memory_type, memory_key) DO UPDATE SET
                    memory_value = excluded.memory_value,
                    frequency = agent_memory.frequency + 1,
                    updated_at = excluded.updated_at
                """,
                (user_id, key, self._sanitize_value(value), now, now),
            )

    def get_preferences(self, user_id: str = DEFAULT_USER_ID) -> dict[str, Any]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT memory_key, memory_value
                FROM agent_memory
                WHERE user_id = ? AND memory_type = 'preference'
                ORDER BY updated_at DESC
                """,
                (user_id,),
            ).fetchall()
        prefs: dict[str, Any] = {}
        for row in rows:
            val = row["memory_value"]
            try:
                prefs[row["memory_key"]] = json.loads(val)
            except Exception:
                prefs[row["memory_key"]] = val
        return prefs

    def get_recent_outcomes(
        self,
        user_id: str = DEFAULT_USER_ID,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT memory_key, memory_value, updated_at
                FROM agent_memory
                WHERE user_id = ? AND memory_type = 'task_outcome'
                ORDER BY updated_at DESC, id DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        outcomes: list[dict[str, Any]] = []
        for row in rows:
            try:
                outcomes.append(json.loads(row["memory_value"]))
            except Exception:
                outcomes.append({"task_id": row["memory_key"], "summary": row["memory_value"]})
        return outcomes

    def get_frequent_tools(self, user_id: str = DEFAULT_USER_ID) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT memory_key, frequency, updated_at
                FROM agent_memory
                WHERE user_id = ? AND memory_type = 'tool_usage'
                ORDER BY frequency DESC, updated_at DESC
                """,
                (user_id,),
            ).fetchall()
        return [
            {"tool": r["memory_key"], "count": r["frequency"], "last_used": r["updated_at"]}
            for r in rows
        ]

    def get_memory_snapshot(self, user_id: str = DEFAULT_USER_ID) -> dict[str, Any]:
        """Inspect complete memory state for a given user."""
        return {
            "user_id": user_id,
            "preferences": self.get_preferences(user_id),
            "frequent_tools": self.get_frequent_tools(user_id),
            "recent_outcomes": self.get_recent_outcomes(user_id, limit=20),
        }

    def clear_memory(self, user_id: str = DEFAULT_USER_ID) -> int:
        """Delete all memory entries scoped strictly to the specified user_id."""
        with db_session(self.db_path) as conn:
            cursor = conn.execute(
                "DELETE FROM agent_memory WHERE user_id = ?",
                (user_id,),
            )
            return int(cursor.rowcount)
