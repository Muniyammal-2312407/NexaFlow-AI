"""Safe File Organizer tool with mandatory preview and human-approval gating."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from config import ALLOWED_ORGANIZE_EXTENSIONS, ALLOWED_WORKSPACE_ROOTS, DEMO_ORGANIZE_DIR
from safety.permissions import SafetyViolationError, ensure_within_workspace
from utils.helpers import ensure_demo_organize_workspace, to_json_safe

CATEGORY_MAP: dict[str, set[str]] = {
    "Data": {".csv", ".xlsx", ".json"},
    "Documents": {".txt", ".md", ".pdf", ".docx"},
    "Images": {".png", ".jpg", ".jpeg", ".svg", ".gif"},
    "Code": {".py", ".js", ".ts", ".html", ".css"},
    "Archives": {".zip", ".tar", ".gz"},
}


def categorize_extension(ext: str) -> str:
    """Map file extension to a clean category folder name."""
    lower = ext.lower()
    for category, extensions in CATEGORY_MAP.items():
        if lower in extensions:
            return category
    return "Other"


def preview_file_organization(
    directory_path: str | Path | None = None,
    allowed_roots: tuple[Path, ...] = ALLOWED_WORKSPACE_ROOTS,
) -> tuple[Path, list[dict[str, str]]]:
    """Inspect top-level files in a workspace directory and build a move plan without modifying files."""
    if directory_path is None:
        ensure_demo_organize_workspace(reset=False)
        target_dir = DEMO_ORGANIZE_DIR
    else:
        target_dir = Path(directory_path)

    resolved_dir = ensure_within_workspace(
        target_dir, allowed_roots=allowed_roots, allow_write=True
    )
    if not resolved_dir.exists() or not resolved_dir.is_dir():
        raise FileNotFoundError(f"Directory does not exist inside workspace: {resolved_dir}")

    proposed_moves: list[dict[str, str]] = []
    for item in sorted(resolved_dir.iterdir()):
        if not item.is_file():
            continue
        ext = item.suffix.lower()
        if ext and ext not in ALLOWED_ORGANIZE_EXTENSIONS:
            continue
        category = categorize_extension(ext)
        dest_path = resolved_dir / category / item.name
        if item.resolve() == dest_path.resolve():
            continue
        proposed_moves.append(
            {
                "filename": item.name,
                "category": category,
                "source": str(item),
                "destination": str(dest_path),
            }
        )
    return resolved_dir, proposed_moves


def execute_approved_moves(
    directory_path: str | Path,
    proposed_moves: list[dict[str, str]],
    approved: bool,
    allowed_roots: tuple[Path, ...] = ALLOWED_WORKSPACE_ROOTS,
) -> dict[str, Any]:
    """Execute pre-approved file moves inside the workspace. Never deletes files."""
    if not approved:
        raise SafetyViolationError(
            "File modification rejected: explicit human approval is required before moving files."
        )

    resolved_dir = ensure_within_workspace(
        directory_path, allowed_roots=allowed_roots, allow_write=True
    )
    moved: list[dict[str, str]] = []
    skipped: list[dict[str, str]] = []

    for move in proposed_moves:
        src = ensure_within_workspace(move["source"], allowed_roots=allowed_roots, allow_write=True)
        dst = ensure_within_workspace(move["destination"], allowed_roots=allowed_roots, allow_write=True)
        if not src.exists() or not src.is_file():
            skipped.append({"filename": move["filename"], "reason": "Source file missing"})
            continue
        if dst.exists():
            skipped.append({"filename": move["filename"], "reason": "Destination file already exists"})
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        moved.append(move)

    return {
        "status": "success",
        "tool": "file_organizer",
        "summary": f"Organized `{resolved_dir.name}`: moved {len(moved)} file(s), skipped {len(skipped)}.",
        "data": to_json_safe(
            {
                "directory": str(resolved_dir),
                "moved_count": len(moved),
                "skipped_count": len(skipped),
                "moved_files": moved,
                "skipped_files": skipped,
            }
        ),
        "charts": [],
        "artifacts": [],
    }


def run_file_organizer(
    directory_path: str | Path | None = None,
    dry_run: bool = True,
    approved: bool = False,
    allowed_roots: tuple[Path, ...] = ALLOWED_WORKSPACE_ROOTS,
    **_: Any,
) -> dict[str, Any]:
    """Preview file organization or execute moves only when explicitly approved."""
    resolved_dir, proposed_moves = preview_file_organization(
        directory_path=directory_path, allowed_roots=allowed_roots
    )

    if not proposed_moves:
        return {
            "status": "success",
            "tool": "file_organizer",
            "summary": f"No unorganized top-level files found in `{resolved_dir.name}`.",
            "data": to_json_safe(
                {
                    "directory": str(resolved_dir),
                    "proposed_moves": [],
                    "moved_files": [],
                    "requires_approval": False,
                }
            ),
            "charts": [],
            "artifacts": [],
        }

    if dry_run or not approved:
        return {
            "status": "pending_approval",
            "tool": "file_organizer",
            "summary": (
                f"Safety Gate: Proposed moving {len(proposed_moves)} file(s) in `{resolved_dir.name}` "
                "into category subfolders. Awaiting explicit user approval."
            ),
            "data": to_json_safe(
                {
                    "directory": str(resolved_dir),
                    "proposed_moves": proposed_moves,
                    "requires_approval": True,
                }
            ),
            "charts": [],
            "artifacts": [],
        }

    return execute_approved_moves(
        directory_path=resolved_dir,
        proposed_moves=proposed_moves,
        approved=True,
        allowed_roots=allowed_roots,
    )
