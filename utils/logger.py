"""Structured logging with automatic secret/API-key redaction."""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path

from config import LOG_FILE

_SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"sk-[0-9A-Za-z\-_]{16,}"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?([^\s'\",;]+)"),
)


def redact_secrets(text: str) -> str:
    """Mask sensitive API keys or tokens before writing to logs or UI."""
    if not text:
        return text
    sanitized = str(text)
    env_key = os.getenv("GEMINI_API_KEY", "").strip()
    if env_key and len(env_key) >= 6:
        sanitized = sanitized.replace(env_key, "[REDACTED_API_KEY]")
    sanitized = _SECRET_PATTERNS[0].sub("[REDACTED_GOOGLE_KEY]", sanitized)
    sanitized = _SECRET_PATTERNS[1].sub("[REDACTED_TOKEN]", sanitized)
    sanitized = _SECRET_PATTERNS[2].sub(r"\1=[REDACTED]", sanitized)
    return sanitized


class SecretRedactingFilter(logging.Filter):
    """Logging filter that ensures no secrets ever reach log files or handlers."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            record.args = tuple(
                redact_secrets(arg) if isinstance(arg, str) else arg
                for arg in record.args
            )
        return True


def get_logger(name: str = "taskpilot", log_file: Path = LOG_FILE) -> logging.Logger:
    """Return a configured logger with secret redaction."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    log_file.parent.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.addFilter(SecretRedactingFilter())

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(SecretRedactingFilter())

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    logger.propagate = False
    return logger
