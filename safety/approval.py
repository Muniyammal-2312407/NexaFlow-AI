"""Human-in-the-loop approval manager and SQLite audit log."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config import DB_PATH
from database.db import db_session, init_db
from utils.helpers import generate_id, safe_json_dumps, utc_now_iso


class ApprovalManager:
    """Creates, tracks, approves, and rejects human-gated actions."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        init_db(self.db_path)

    def create_request(
        self,
        task_id: str | None,
        action_type: str,
        target_path: str,
        proposed_changes: dict[str, Any] | list[dict[str, Any]],
    ) -> str:
        """Persist a new pending approval request and return its approval_id."""
        approval_id = generate_id("apr")
        now = utc_now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO safety_audit (
                    approval_id, task_id, action_type, target_path,
                    proposed_changes, decision, created_at
                ) VALUES (?, ?, ?, ?, ?, 'PENDING', ?)
                """,
                (
                    approval_id,
                    task_id,
                    action_type,
                    str(target_path),
                    safe_json_dumps(proposed_changes),
                    now,
                ),
            )
        return approval_id

    def record_decision(
        self,
        approval_id: str,
        approved: bool,
        reason: str = "",
        decided_by: str = "user",
    ) -> dict[str, Any]:
        """Mark an approval request as APPROVED or REJECTED."""
        decision = "APPROVED" if approved else "REJECTED"
        now = utc_now_iso()
        with db_session(self.db_path) as conn:
            cursor = conn.execute(
                """
                UPDATE safety_audit
                SET decision = ?, reason = ?, decided_by = ?, decided_at = ?
                WHERE approval_id = ?
                """,
                (decision, reason, decided_by, now, approval_id),
            )
            if cursor.rowcount == 0:
                raise KeyError(f"Approval request '{approval_id}' not found.")
        return self.get_request(approval_id)  # type: ignore[return-value]

    def mark_executed(self, approval_id: str, execution_note: str = "") -> None:
        """Record that an approved action was actually executed."""
        now = utc_now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                UPDATE safety_audit
                SET decision = 'EXECUTED', reason = COALESCE(NULLIF(?, ''), reason), decided_at = ?
                WHERE approval_id = ?
                """,
                (execution_note, now, approval_id),
            )

    def get_request(self, approval_id: str) -> dict[str, Any] | None:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM safety_audit WHERE approval_id = ?",
                (approval_id,),
            ).fetchone()
        if not row:
            return None
        return self._deserialize_row(dict(row))

    def list_requests(self, decision: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        query = "SELECT * FROM safety_audit"
        params: list[Any] = []
        if decision and decision != "ALL":
            query += " WHERE decision = ?"
            params.append(decision)
        query += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(limit)
        with db_session(self.db_path) as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._deserialize_row(dict(r)) for r in rows]

    @staticmethod
    def _deserialize_row(item: dict[str, Any]) -> dict[str, Any]:
        try:
            item["proposed_changes"] = json.loads(item["proposed_changes"])
        except Exception:
            item["proposed_changes"] = []
        return item
