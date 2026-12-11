"""Persistent Background Job Manager backed by SQLite."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from agent.executor import AgentExecutor
from config import DB_PATH, DEFAULT_USER_ID
from database.jobs import JobRepository
from utils.logger import get_logger

logger = get_logger("taskpilot.jobs")


class BackgroundJobManager:
    """Schedules, tracks, deduplicates, and recovers persistent background jobs."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self.repo = JobRepository(db_path)
        self.executor = AgentExecutor(db_path=db_path)
        self._active_threads: dict[str, threading.Thread] = {}
        self._lock = threading.Lock()

    def submit_job(
        self,
        user_request: str,
        attached_file_path: str | Path | None = None,
        target_directory: str | Path | None = None,
        ai_provider: str | None = None,
        max_retries: int | None = None,
        user_id: str = DEFAULT_USER_ID,
        idempotency_key: str | None = None,
        run_async: bool = True,
    ) -> tuple[dict[str, Any], bool]:
        """Queue a job and execute asynchronously (or synchronously if run_async=False)."""
        job, is_dup = self.executor.prepare_job(
            user_request=user_request,
            attached_file_path=attached_file_path,
            target_directory=target_directory,
            ai_provider=ai_provider,
            max_retries=max_retries,
            user_id=user_id,
            idempotency_key=idempotency_key,
        )
        if is_dup:
            logger.info("Duplicate execution prevented for idempotency_key=%s (job=%s)", idempotency_key, job["job_id"])
            return job, True

        job_id = job["job_id"]
        if run_async:
            self._spawn_worker(job_id)
        else:
            self.executor.execute_job(job_id)
        return self.repo.get_job(job_id) or job, False

    def _spawn_worker(self, job_id: str) -> None:
        with self._lock:
            existing = self._active_threads.get(job_id)
            if existing and existing.is_alive():
                return

            def _run() -> None:
                try:
                    self.executor.execute_job(job_id)
                except Exception as exc:
                    logger.error("Background job %s crashed: %s", job_id, exc)
                finally:
                    with self._lock:
                        self._active_threads.pop(job_id, None)

            t = threading.Thread(target=_run, name=f"tp-job-{job_id}", daemon=True)
            self._active_threads[job_id] = t
            t.start()

    def wait_for_job(self, job_id: str, timeout: float = 15.0) -> dict[str, Any] | None:
        """Wait for a background worker thread (useful for tests & CLI validation)."""
        t = self._active_threads.get(job_id)
        if t and t.is_alive():
            t.join(timeout=timeout)
        return self.repo.get_job(job_id)

    def recover_interrupted_jobs(self, run_async: bool = False) -> list[str]:
        """Resume jobs left in QUEUED or RUNNING after restart without repeating completed steps."""
        interrupted = self.repo.list_interrupted_jobs()
        recovered_ids: list[str] = []
        for job in interrupted:
            jid = job["job_id"]
            with self._lock:
                t = self._active_threads.get(jid)
                if t and t.is_alive():
                    continue
            logger.info("Recovering interrupted job %s (status=%s, step=%d/%d)", jid, job["status"], job["current_step"], job["total_steps"])
            if run_async:
                self._spawn_worker(jid)
            else:
                self.executor.execute_job(jid)
            recovered_ids.append(jid)
        return recovered_ids

    def list_jobs(self, status_filter: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
        return self.repo.list_jobs(status_filter=status_filter, limit=limit)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        return self.repo.get_job(job_id)
