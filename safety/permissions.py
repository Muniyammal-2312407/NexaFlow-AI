"""Workspace permission boundaries and read/write access controls."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from config import ALLOWED_WORKSPACE_ROOTS, PROJECT_ROOT


class SafetyViolationError(PermissionError):
    """Raised when an operation attempts to violate TaskPilot AI safety boundaries."""


PROTECTED_FILES = {".env", ".env.local", "taskpilot.db", ".gitignore"}
PROTECTED_DIRS = {".git", ".venv", "venv", "__pycache__"}


def ensure_within_workspace(
    target_path: str | Path,
    allowed_roots: Iterable[Path] = ALLOWED_WORKSPACE_ROOTS,
    allow_write: bool = False,
) -> Path:
    """Resolve a path and verify it stays strictly within allowed workspace roots."""
    if not target_path or str(target_path).strip() == "":
        raise SafetyViolationError("Empty file path is not allowed.")

    raw = Path(target_path)
    candidate = raw if raw.is_absolute() else (PROJECT_ROOT / raw)
    resolved = candidate.resolve()

    resolved_roots = [Path(r).resolve() for r in allowed_roots]
    if not any(resolved == root or resolved.is_relative_to(root) for root in resolved_roots):
        raise SafetyViolationError(
            f"Access denied: '{resolved}' is outside the authorized TaskPilot workspace."
        )

    if resolved.name in PROTECTED_FILES:
        raise SafetyViolationError(
            f"Access denied: '{resolved.name}' is a protected configuration/database file."
        )

    if any(part in PROTECTED_DIRS for part in resolved.parts):
        raise SafetyViolationError(
            f"Access denied: '{resolved}' targets a protected system directory."
        )

    if allow_write:
        # Prevent modifying source code modules via agent file tools
        protected_code_dirs = {
            (PROJECT_ROOT / "agent").resolve(),
            (PROJECT_ROOT / "safety").resolve(),
            (PROJECT_ROOT / "database").resolve(),
            (PROJECT_ROOT / "tools").resolve(),
            (PROJECT_ROOT / "utils").resolve(),
        }
        if any(resolved == d or resolved.is_relative_to(d) for d in protected_code_dirs):
            raise SafetyViolationError(
                "Modification denied: Agent cannot modify application source code directories."
            )

    return resolved


def check_operation_permitted(operation: str) -> None:
    """Block dangerous operations such as file deletion or shell execution."""
    forbidden = {"delete", "unlink", "rmdir", "shell", "exec", "eval", "subprocess"}
    op = operation.strip().lower()
    if op in forbidden:
        raise SafetyViolationError(
            f"Operation '{operation}' is permanently blocked by TaskPilot AI safety policy."
        )
