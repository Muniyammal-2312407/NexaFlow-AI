"""Working and persistent memory modules for TaskPilot AI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from config import AGENT_STAGES, DB_PATH, DEFAULT_USER_ID
from database.memory_store import PersistentMemoryStore
from utils.helpers import to_json_safe, utc_now_iso
from utils.logger import redact_secrets


@dataclass
class AgentMemory:
    """Holds intermediate tool outputs, charts, artifacts, stages, and logs for a task."""

    task_id: str
    user_request: str
    tool_outputs: dict[str, dict[str, Any]] = field(default_factory=dict)
    charts: list[dict[str, Any]] = field(default_factory=list)
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    step_results: list[dict[str, Any]] = field(default_factory=list)
    stage_states: dict[str, str] = field(
        default_factory=lambda: {stage: "pending" for stage in AGENT_STAGES}
    )
    logs: list[dict[str, str]] = field(default_factory=list)
    run_output_dir: str | None = None
    security_warnings: list[str] = field(default_factory=list)

    def set_stage(self, stage: str, state: str) -> None:
        if stage in self.stage_states:
            self.stage_states[stage] = state

    def log(self, stage: str, level: str, message: str) -> None:
        self.logs.append(
            {
                "timestamp": utc_now_iso(),
                "stage": stage,
                "level": level,
                "message": redact_secrets(message),
            }
        )

    def store_tool_result(self, tool_name: str, result: dict[str, Any]) -> None:
        data = result.get("data", {})
        self.tool_outputs[tool_name] = data
        scan = data.get("untrusted_content_scan") if isinstance(data, dict) else None
        if isinstance(scan, dict) and scan.get("is_suspicious"):
            note = str(scan.get("note", "Untrusted embedded instructions detected."))
            if note not in self.security_warnings:
                self.security_warnings.append(note)
                self.log("Safety Check", "WARNING", note)
        if result.get("charts"):
            self.charts.extend(result["charts"])
        if result.get("artifacts"):
            existing_paths = {a.get("path") for a in self.artifacts}
            for art in result["artifacts"]:
                if art.get("path") not in existing_paths:
                    self.artifacts.append(art)
                    existing_paths.add(art.get("path"))

    def update_artifact_paths(self, moved_files: list[dict[str, str]]) -> None:
        """Update artifact download paths after File Organizer moves generated outputs."""
        move_map = {str(m["source"]): str(m["destination"]) for m in moved_files}
        for art in self.artifacts:
            cur = str(art.get("path", ""))
            if cur in move_map:
                art["path"] = move_map[cur]

    def build_report_context(self) -> dict[str, Any]:
        ctx = dict(self.tool_outputs)
        ctx["_charts"] = list(self.charts)
        return ctx

    def to_snapshot(self) -> dict[str, Any]:
        return to_json_safe(
            {
                "task_id": self.task_id,
                "user_request": self.user_request,
                "tool_outputs": self.tool_outputs,
                "charts": self.charts,
                "artifacts": self.artifacts,
                "step_results": self.step_results,
                "stage_states": self.stage_states,
                "logs": self.logs,
                "run_output_dir": self.run_output_dir,
                "security_warnings": self.security_warnings,
            }
        )

    @classmethod
    def from_snapshot(cls, snapshot: dict[str, Any]) -> "AgentMemory":
        return cls(
            task_id=snapshot.get("task_id", ""),
            user_request=snapshot.get("user_request", ""),
            tool_outputs=dict(snapshot.get("tool_outputs", {})),
            charts=list(snapshot.get("charts", [])),
            artifacts=list(snapshot.get("artifacts", [])),
            step_results=list(snapshot.get("step_results", [])),
            stage_states=dict(
                snapshot.get("stage_states", {stage: "pending" for stage in AGENT_STAGES})
            ),
            logs=list(snapshot.get("logs", [])),
            run_output_dir=snapshot.get("run_output_dir"),
            security_warnings=list(snapshot.get("security_warnings", [])),
        )


def get_persistent_memory(db_path=DB_PATH) -> PersistentMemoryStore:
    """Factory for SQLite-backed long-term user memory."""
    return PersistentMemoryStore(db_path=db_path)


def summarize_user_memory_context(
    db_path=DB_PATH,
    user_id: str = DEFAULT_USER_ID,
) -> dict[str, Any]:
    """Return a non-sensitive summary of user preferences and past tool usage."""
    store = PersistentMemoryStore(db_path=db_path)
    return store.get_memory_snapshot(user_id=user_id)
