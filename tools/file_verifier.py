"""File Verification Tool validating saved workbooks, reports, and organized outputs on disk."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import openpyxl

from config import ALLOWED_WORKSPACE_ROOTS
from safety.permissions import ensure_within_workspace
from utils.helpers import to_json_safe


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def run_file_verifier(
    file_paths: list[str | Path] | None = None,
    require_summary_sheet: bool = False,
    allowed_roots: tuple[Path, ...] = ALLOWED_WORKSPACE_ROOTS,
    **_: Any,
) -> dict[str, Any]:
    """Verify generated/organized files exist, are non-empty, readable, and valid."""
    targets = file_paths or []
    verified_files: list[dict[str, Any]] = []
    all_passed = len(targets) > 0

    for raw_path in targets:
        entry: dict[str, Any] = {"file_path": str(raw_path), "passed": False, "details": ""}
        try:
            resolved = ensure_within_workspace(raw_path, allowed_roots=allowed_roots, allow_write=False)
            if not resolved.exists() or not resolved.is_file():
                entry["details"] = "File missing on disk"
                all_passed = False
                verified_files.append(entry)
                continue

            size_bytes = resolved.stat().st_size
            if size_bytes <= 0:
                entry["details"] = "File is empty (0 bytes)"
                all_passed = False
                verified_files.append(entry)
                continue

            ext = resolved.suffix.lower()
            extra_info = f"size={size_bytes} bytes, sha256={_sha256(resolved)}"
            if ext == ".xlsx":
                wb = openpyxl.load_workbook(resolved, read_only=True, data_only=True)
                try:
                    sheets = list(wb.sheetnames)
                finally:
                    wb.close()
                if require_summary_sheet and "Summary" not in sheets:
                    entry["details"] = f"Missing 'Summary' worksheet; found {sheets}"
                    all_passed = False
                    verified_files.append(entry)
                    continue
                extra_info += f", sheets={sheets}"
            elif ext in {".md", ".html", ".txt", ".csv"}:
                content = resolved.read_text(encoding="utf-8", errors="replace")
                if not content.strip():
                    entry["details"] = "Text file contains only whitespace"
                    all_passed = False
                    verified_files.append(entry)
                    continue

            entry["file_name"] = resolved.name
            entry["size_bytes"] = size_bytes
            entry["passed"] = True
            entry["details"] = extra_info
        except Exception as exc:
            entry["details"] = str(exc)
            all_passed = False

        verified_files.append(entry)

    passed_count = sum(1 for v in verified_files if v["passed"])
    summary = (
        f"Verified {passed_count}/{len(verified_files)} artifact(s) on disk."
        if verified_files
        else "No file paths provided for verification."
    )

    return {
        "status": "success" if all_passed else "error",
        "tool": "file_verifier",
        "summary": summary,
        "data": to_json_safe(
            {
                "all_passed": all_passed,
                "verified_count": passed_count,
                "total_checked": len(verified_files),
                "files": verified_files,
            }
        ),
        "charts": [],
        "artifacts": [],
    }
