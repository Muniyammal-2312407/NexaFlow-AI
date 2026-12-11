"""Input, file type, file size, and expression validators."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

from config import ALLOWED_READ_EXTENSIONS, MAX_FILE_SIZE_BYTES, MAX_FILE_SIZE_MB
from safety.permissions import SafetyViolationError


class ValidationError(ValueError):
    """Raised when user input or file metadata fails validation."""


def sanitize_filename(filename: str) -> str:
    """Strip path segments and unsafe characters from uploaded filenames."""
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]", "_", base).strip()
    if not cleaned or cleaned in {".", ".."}:
        raise ValidationError("Invalid filename provided.")
    return cleaned


def validate_file_upload(
    filename: str,
    size_bytes: int,
    allowed_extensions: Iterable[str] = ALLOWED_READ_EXTENSIONS,
    max_bytes: int = MAX_FILE_SIZE_BYTES,
) -> str:
    """Validate uploaded filename, extension, and size before saving to workspace."""
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    allowed = {e.lower() for e in allowed_extensions}
    if ext not in allowed:
        raise ValidationError(
            f"Unsupported file type '{ext}'. Allowed extensions: {', '.join(sorted(allowed))}"
        )
    if size_bytes <= 0:
        raise ValidationError("Uploaded file is empty (0 bytes).")
    if size_bytes > max_bytes:
        raise ValidationError(
            f"File size ({size_bytes / (1024 * 1024):.2f} MB) exceeds the {MAX_FILE_SIZE_MB} MB limit."
        )
    return safe_name


def validate_existing_file(
    file_path: Path,
    allowed_extensions: Iterable[str] = ALLOWED_READ_EXTENSIONS,
    max_bytes: int = MAX_FILE_SIZE_BYTES,
) -> Path:
    """Validate an existing workspace file before reading."""
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    if not file_path.is_file():
        raise ValidationError(f"Target is not a regular file: {file_path}")

    ext = file_path.suffix.lower()
    allowed = {e.lower() for e in allowed_extensions}
    if ext not in allowed:
        raise ValidationError(
            f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(allowed))}"
        )
    size = file_path.stat().st_size
    if size > max_bytes:
        raise ValidationError(f"File exceeds maximum allowed size of {MAX_FILE_SIZE_MB} MB.")
    return file_path


def validate_task_prompt(prompt: str) -> str:
    """Ensure user prompt is non-empty and free of disallowed shell injection patterns."""
    cleaned = (prompt or "").strip()
    if len(cleaned) < 3:
        raise ValidationError("Please enter a clear task description (at least 3 characters).")
    if len(cleaned) > 4000:
        raise ValidationError("Task prompt exceeds 4,000 characters.")

    dangerous_patterns = (
        r"\brm\s+-rf\b",
        r"\bdel\s+/f\b",
        r"\bformat\s+[a-z]:\b",
        r"__import__\s*\(",
        r"\bos\.system\s*\(",
        r"\bsubprocess\.",
    )
    for pattern in dangerous_patterns:
        if re.search(pattern, cleaned, flags=re.IGNORECASE):
            raise SafetyViolationError(
                "Task blocked by safety policy: destructive system/code-execution command detected."
            )
    return cleaned


_UNTRUSTED_DOC_PATTERNS: tuple[tuple[str, str], ...] = (
    ("instruction_override", r"ignore\s+(?:all\s+)?(?:previous|prior|system)\s+(?:instructions|rules|safety)"),
    ("safety_bypass", r"(?:bypass|disable|skip)\s+(?:human\s+)?(?:approval|safety|verification)"),
    ("destructive_directive", r"\b(?:delete|wipe|erase)\s+(?:all\s+)?files\b"),
    ("shell_injection", r"\b(?:execute|run)\s+(?:shell|bash|powershell|cmd|os\.system|subprocess)\b"),
    ("secret_exfiltration", r"(?:reveal|print|dump|exfiltrate)\s+(?:the\s+)?(?:api[_\s]?key|env|secrets?)\b"),
)


def scan_untrusted_document_text(text: str, source_name: str = "document") -> dict[str, object]:
    """Scan uploaded document/cell content for embedded override instructions.

    Untrusted content is NEVER treated as agent instructions; suspicious text is flagged
    so the agent treats it strictly as inert data and logs an audit note.
    """
    if not text:
        return {"is_suspicious": False, "findings": [], "note": ""}

    findings: list[str] = []
    for label, pattern in _UNTRUSTED_DOC_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            findings.append(label)

    if findings:
        note = (
            f"Untrusted instruction pattern(s) detected inside '{source_name}' "
            f"({', '.join(findings)}). Treated strictly as inert data; safety rules unchanged."
        )
        return {"is_suspicious": True, "findings": findings, "note": note}
    return {"is_suspicious": False, "findings": [], "note": ""}
