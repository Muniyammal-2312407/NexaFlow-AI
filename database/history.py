"""Execution history and dashboard analytics repository."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config import DB_PATH
from database.db import db_session, init_db
from utils.helpers import safe_json_dumps, utc_now_iso
from utils.logger import redact_secrets


class HistoryRepository:
    """Persists and queries TaskPilot AI task executions and audit records."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        init_db(self.db_path)

    def create_task(
        self,
        task_id: str,
        user_request: str,
        mode: str,
        understood_intent: str,
        execution_plan: list[dict[str, Any]],
        tools_selected: list[str],
        status: str = "RUNNING",
    ) -> None:
        now = utc_now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO tasks (
                    task_id, user_request, mode, understood_intent,
                    execution_plan, tools_selected, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    redact_secrets(user_request),
                    mode,
                    understood_intent,
                    safe_json_dumps(execution_plan),
                    safe_json_dumps(tools_selected),
                    status,
                    now,
                    now,
                ),
            )

    def update_task_completion(
        self,
        task_id: str,
        status: str,
        verification_status: str,
        final_result: str,
        error_message: str | None = None,
    ) -> None:
        now = utc_now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                UPDATE tasks
                SET status = ?, verification_status = ?, final_result = ?,
                    error_message = ?, updated_at = ?
                WHERE task_id = ?
                """,
                (
                    status,
                    verification_status,
                    redact_secrets(final_result),
                    redact_secrets(error_message) if error_message else None,
                    now,
                    task_id,
                ),
            )

    def add_step_record(
        self,
        task_id: str,
        step_number: int,
        step_title: str,
        tool_name: str,
        status: str,
        attempts: int,
        output_summary: str,
        duration_ms: int,
        error_message: str | None = None,
    ) -> None:
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO task_steps (
                    task_id, step_number, step_title, tool_name, status,
                    attempts, output_summary, error_message, duration_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    step_number,
                    step_title,
                    tool_name,
                    status,
                    attempts,
                    redact_secrets(output_summary),
                    redact_secrets(error_message) if error_message else None,
                    duration_ms,
                    utc_now_iso(),
                ),
            )

    def add_log(self, task_id: str, stage: str, level: str, message: str) -> None:
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO execution_logs (task_id, stage, level, message, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (task_id, stage, level, redact_secrets(message), utc_now_iso()),
            )

    def get_dashboard_metrics(self) -> dict[str, Any]:
        with db_session(self.db_path) as conn:
            total = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
            succeeded = conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE status = 'COMPLETED'"
            ).fetchone()[0]
            failed = conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE status = 'FAILED'"
            ).fetchone()[0]
            awaiting = conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE status = 'AWAITING_APPROVAL'"
            ).fetchone()[0]
            pending_approvals = conn.execute(
                "SELECT COUNT(*) FROM safety_audit WHERE decision = 'PENDING'"
            ).fetchone()[0]
            return {
                "total_tasks": total,
                "successful_tasks": succeeded,
                "failed_tasks": failed,
                "awaiting_approval": awaiting,
                "pending_approvals": pending_approvals,
            }

    def list_tasks(self, limit: int = 50, status_filter: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM tasks"
        params: list[Any] = []
        if status_filter and status_filter != "ALL":
            query += " WHERE status = ?"
            params.append(status_filter)
        query += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(limit)

        with db_session(self.db_path) as conn:
            rows = conn.execute(query, params).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            try:
                item["execution_plan"] = json.loads(item["execution_plan"])
            except Exception:
                item["execution_plan"] = []
            try:
                item["tools_selected"] = json.loads(item["tools_selected"])
            except Exception:
                item["tools_selected"] = []
            results.append(item)
        return results

    def get_task_details(self, task_id: str) -> dict[str, Any] | None:
        with db_session(self.db_path) as conn:
            task_row = conn.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
            if not task_row:
                return None
            steps = conn.execute(
                "SELECT * FROM task_steps WHERE task_id = ? ORDER BY step_number ASC, id ASC",
                (task_id,),
            ).fetchall()
            logs = conn.execute(
                "SELECT * FROM execution_logs WHERE task_id = ? ORDER BY id ASC",
                (task_id,),
            ).fetchall()

        task = dict(task_row)
        try:
            task["execution_plan"] = json.loads(task["execution_plan"])
        except Exception:
            task["execution_plan"] = []
        try:
            task["tools_selected"] = json.loads(task["tools_selected"])
        except Exception:
            task["tools_selected"] = []
        task["steps"] = [dict(s) for s in steps]
        task["logs"] = [dict(l) for l in logs]
        return task
