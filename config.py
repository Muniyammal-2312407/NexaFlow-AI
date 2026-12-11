"""Central configuration for NexaFlow AI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Brand Identity
APP_NAME = "NexaFlow AI"
APP_TAGLINE = "From Intent to Action."

# Base workspace paths
PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")

ASSETS_DIR = PROJECT_ROOT / "assets"
LOGO_ICON_PNG = ASSETS_DIR / "nexaflow_icon.png"
LOGO_ICON_SVG = ASSETS_DIR / "nexaflow_icon.svg"
LOGO_FULL_SVG = ASSETS_DIR / "nexaflow_logo.svg"
SAMPLE_DATA_DIR = PROJECT_ROOT / "sample_data"
DEMO_ORGANIZE_DIR = SAMPLE_DATA_DIR / "demo_workspace"
UPLOADS_DIR = PROJECT_ROOT / "uploads"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
REPORTS_DIR = OUTPUTS_DIR / "reports"
WORKBOOKS_DIR = OUTPUTS_DIR / "workbooks"
DB_DIR = PROJECT_ROOT / "data"
DB_PATH = DB_DIR / "taskpilot.db"
LOG_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOG_DIR / "nexaflow.log"

# Ensure runtime directories exist
for _directory in (ASSETS_DIR, UPLOADS_DIR, REPORTS_DIR, WORKBOOKS_DIR, DB_DIR, LOG_DIR, SAMPLE_DATA_DIR):
    _directory.mkdir(parents=True, exist_ok=True)

# Allowed workspace roots for file operations (strictly sandboxed)
ALLOWED_WORKSPACE_ROOTS = (
    PROJECT_ROOT,
    SAMPLE_DATA_DIR,
    UPLOADS_DIR,
    OUTPUTS_DIR,
)

# File validation limits
MAX_FILE_SIZE_MB = 25
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
ALLOWED_READ_EXTENSIONS = {".csv", ".xlsx", ".txt", ".md", ".json"}
DEFAULT_USER_ID = "default_user"
ALLOWED_ORGANIZE_EXTENSIONS = {
    ".csv", ".txt", ".md", ".json", ".pdf", ".docx", ".xlsx",
    ".png", ".jpg", ".jpeg", ".svg", ".gif",
    ".py", ".js", ".ts", ".html", ".css",
    ".zip", ".tar", ".gz",
}

# Agent execution settings
DEFAULT_MAX_RETRIES = 2
DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# UI Theme Palette (Midnight Indigo & Electric Violet)
THEME = {
    "background": "#101426",
    "sidebar": "#191F38",
    "chat_surface": "#141A30",
    "card": "#1C2440",
    "primary": "#7657F6",
    "accent": "#7657F6",
    "secondary_accent": "#A78BFA",
    "text": "#F8FAFF",
    "muted": "#A7AEC4",
    "border": "#303956",
    "success": "#22C993",
    "warning": "#F5B84B",
    "danger": "#F07878",
}

# Friendly Activity Panel stage mapping
ACTIVITY_STAGE_LABELS = [
    ("User Input", "Understanding request"),
    ("Task Understanding", "Understanding request"),
    ("Planning", "Planning task"),
    ("Tool Selection", "Selecting tools"),
    ("Safety Check", "Checking permissions"),
    ("Execution", "Executing tools"),
    ("Approval Gate", "Waiting for approval"),
    ("Verification", "Verifying results"),
    ("Final Result", "Preparing final response"),
]

# Workflow stages shown in UI
AGENT_STAGES = [
    "User Input",
    "Task Understanding",
    "Planning",
    "Tool Selection",
    "Safety Check",
    "Execution",
    "Verification",
    "Final Result",
]


@dataclass
class RuntimeConfig:
    """Runtime configuration snapshot (never exposes raw API keys in logs)."""

    ai_provider: str
    gemini_model: str
    max_retries: int
    workspace_root: Path

    @property
    def has_gemini_key(self) -> bool:
        key = get_gemini_api_key()
        return bool(key and len(key.strip()) > 10 and "your_" not in key.lower())

    @property
    def active_mode(self) -> str:
        if self.ai_provider == "gemini" and self.has_gemini_key:
            return "Gemini AI Mode"
        return "Local Deterministic Mode (No API Key)"


def get_gemini_api_key() -> str:
    """Fetch Gemini API key from environment variables only."""
    return os.getenv("GEMINI_API_KEY", "").strip()


def get_runtime_config(
    preferred_provider: str | None = None,
    max_retries: int | None = None,
) -> RuntimeConfig:
    """Build current runtime configuration from environment and optional overrides."""
    env_provider = (
        os.getenv("NEXAFLOW_AI_PROVIDER") or os.getenv("TASKPILOT_AI_PROVIDER", "auto")
    ).strip().lower()
    provider = (preferred_provider or env_provider).lower()
    key_available = bool(get_gemini_api_key() and "your_" not in get_gemini_api_key().lower())
    if provider == "auto":
        provider = "gemini" if key_available else "local"
    elif provider == "gemini" and not key_available:
        provider = "local"

    return RuntimeConfig(
        ai_provider=provider,
        gemini_model=os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
        max_retries=DEFAULT_MAX_RETRIES if max_retries is None else max(0, min(max_retries, 5)),
        workspace_root=PROJECT_ROOT,
    )
