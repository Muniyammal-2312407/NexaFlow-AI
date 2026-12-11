"""SQLite persistence repository for background execution jobs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config import DB_PATH, DEFAULT_USER_ID
from database.db import db_session, init_db
from utils.helpers import safe_json_dumps, utc_now_iso
from utils.logger import redact_secrets


class JobRepository:
    """Stores, updates, deduplicates, and recovers persistent background jobs."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        init_db(self.db_path)

    def find_active_or_recent_by_key(self, idempotency_key: str) -> dict[str, Any] | None:
        """Return existing non-failed job with the same idempotency_key to prevent duplicates."""
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM background_jobs
                WHERE idempotency_key = ?
                  AND status IN ('QUEUED', 'RUNNING', 'WAITING_FOR_APPROVAL', 'COMPLETED')
                LIMIT 1
                """,
                (idempotency_key,),
            ).fetchone()
        return self._deserialize(dict(row)) if row else None

    def create_job(
        self,
        job_id: str,
        task_id: str,
        idempotency_key: str | None,
        user_request: str,
        mode: str,
        plan: list[dict[str, Any]],
        attached_file_path: str | None = None,
        target_directory: str | None = None,
        ai_provider: str | None = None,
        max_retries: int = 2,
        user_id: str = DEFAULT_USER_ID,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO background_jobs (
                    job_id, task_id, idempotency_key, user_id, user_request, mode, status,
                    current_step, total_steps, progress_pct, plan_json, completed_steps_json,
                    memory_snapshot_json, executed_actions_json, pending_approval_id,
                    attached_file_path, target_directory, ai_provider, max_retries,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'QUEUED', 0, ?, 0, ?, '[]', '{}', '[]', NULL, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    task_id,
                    idempotency_key,
                    user_id,
                    redact_secrets(user_request),
                    mode,
                    len(plan),
                    safe_json_dumps(plan),
                    attached_file_path,
                    target_directory,
                    ai_provider,
                    max_retries,
                    now,
                    now,
                ),
            )
        return self.get_job(job_id)  # type: ignore[return-value]

    def update_progress(
        self,
        job_id: str,
        status: str,
        current_step: int,
        total_steps: int,
        completed_steps: list[dict[str, Any]],
        memory_snapshot: dict[str, Any],
        executed_actions: list[str],
        pending_approval_id: str | None = None,
        error_message: str | None = None,
        started_at: str | None = None,
        completed_at: str | None = None,
    ) -> None:
        now = utc_now_iso()
        pct = int((current_step / total_steps) * 100) if total_steps > 0 else 0
        if status == "COMPLETED":
            pct = 100
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                UPDATE background_jobs
                SET status = ?,
                    current_step = ?,
                    total_steps = ?,
                    progress_pct = ?,
                    completed_steps_json = ?,
                    memory_snapshot_json = ?,
                    executed_actions_json = ?,
                    pending_approval_id = ?,
                    error_message = ?,
                    started_at = COALESCE(?, started_at),
                    completed_at = COALESCE(?, completed_at),
                    updated_at = ?
                WHERE job_id = ?
                """,
                (
                    status,
                    current_step,
                    total_steps,
                    pct,
                    safe_json_dumps(completed_steps),
                    safe_json_dumps(memory_snapshot),
                    safe_json_dumps(executed_actions),
                    pending_approval_id,
                    redact_secrets(error_message) if error_message else None,
                    started_at,
                    completed_at,
                    now,
                    job_id,
                ),
            )

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM background_jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
        return self._deserialize(dict(row)) if row else None

    def get_job_by_approval(self, approval_id: str) -> dict[str, Any] | None:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM background_jobs WHERE pending_approval_id = ? LIMIT 1",
                (approval_id,),
            ).fetchone()
        return self._deserialize(dict(row)) if row else None

    def list_jobs(self, status_filter: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
        query = "SELECT * FROM background_jobs"
        params: list[Any] = []
        if status_filter and status_filter != "ALL":
            query += " WHERE status = ?"
            params.append(status_filter)
        query += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(limit)
        with db_session(self.db_path) as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._deserialize(dict(r)) for r in rows]

    def list_interrupted_jobs(self) -> list[dict[str, Any]]:
        """Return jobs stranded in QUEUED or RUNNING (e.g., after an app restart)."""
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM background_jobs
                WHERE status IN ('QUEUED', 'RUNNING')
                ORDER BY created_at ASC
                """
            ).fetchall()
        return [self._deserialize(dict(r)) for r in rows]

    @staticmethod
    def _deserialize(item: dict[str, Any]) -> dict[str, Any]:
        for field_name, default_val in (
            ("plan_json", []),
            ("completed_steps_json", []),
            ("memory_snapshot_json", {}),
            ("executed_actions_json", []),
        ):
            target_key = field_name.replace("_json", "")
            try:
                item[target_key] = json.loads(item[field_name])
            except Exception:
                item[target_key] = default_val
        return item
