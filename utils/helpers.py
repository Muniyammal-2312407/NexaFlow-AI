"""General helper utilities for JSON serialization, formatting, and demo seeding."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from config import DEMO_ORGANIZE_DIR, OUTPUTS_DIR, SAMPLE_DATA_DIR


def generate_id(prefix: str = "task") -> str:
    """Generate a short, readable unique identifier."""
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def to_json_safe(obj: Any) -> Any:
    """Recursively convert NumPy/Pandas/Path objects into JSON-serializable Python types."""
    if obj is None or isinstance(obj, (str, bool, int)):
        return obj
    if isinstance(obj, float):
        if np.isnan(obj) or np.isinf(obj):
            return None
        return obj
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        val = float(obj)
        return None if (np.isnan(val) or np.isinf(val)) else val
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, pd.Timestamp):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {str(k): to_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_json_safe(item) for item in obj]
    return str(obj)


def safe_json_dumps(obj: Any, indent: int = 2) -> str:
    """Serialize any structure safely to JSON."""
    return json.dumps(to_json_safe(obj), indent=indent, ensure_ascii=False)


def format_currency(value: float | int | None) -> str:
    """Format numeric value as currency string."""
    if value is None:
        return "$0.00"
    return f"${float(value):,.2f}"


def ensure_demo_organize_workspace(reset: bool = False) -> Path:
    """Create or reset a safe demo folder with mixed file types for File Organizer demos."""
    DEMO_ORGANIZE_DIR.mkdir(parents=True, exist_ok=True)
    if reset:
        for child in list(DEMO_ORGANIZE_DIR.rglob("*")):
            if child.is_file():
                child.unlink()
        for child in sorted(DEMO_ORGANIZE_DIR.rglob("*"), reverse=True):
            if child.is_dir():
                child.rmdir()

    existing_files = [p for p in DEMO_ORGANIZE_DIR.iterdir() if p.is_file()]
    if not existing_files or reset:
        demo_files = {
            "q1_sales_summary.csv": "product,revenue\nLaptop Pro,12000\nMouse,1500\n",
            "meeting_notes.txt": "Discussed Q1 product roadmap and AI agent automation milestones.\n",
            "architecture_notes.md": "# NexaFlow Architecture\nModular planner, safety gate, and tools.\n",
            "brand_banner.svg": "<svg xmlns='http://www.w3.org/2000/svg' width='100' height='40'></svg>\n",
            "etl_helper.py": "def normalize(val: str) -> str:\n    return val.strip().lower()\n",
            "archive_bundle.zip": "PK\x05\x06" + "\x00" * 18,
        }
        for filename, content in demo_files.items():
            target = DEMO_ORGANIZE_DIR / filename
            if not target.exists():
                target.write_text(content, encoding="utf-8")

    return DEMO_ORGANIZE_DIR


def ensure_sample_sales_workbook(force: bool = False) -> Path:
    """Create a realistic multi-sheet sample_sales.xlsx workbook from sample_sales.csv."""
    SAMPLE_DATA_DIR.mkdir(parents=True, exist_ok=True)
    xlsx_path = SAMPLE_DATA_DIR / "sample_sales.xlsx"
    if xlsx_path.exists() and not force:
        return xlsx_path

    csv_path = SAMPLE_DATA_DIR / "sample_sales.csv"
    if csv_path.exists():
        sales_df = pd.read_csv(csv_path)
    else:
        sales_df = pd.DataFrame(
            [
                {"order_id": "ORD-1001", "date": "2026-01-03", "product": "Laptop Pro 15", "category": "Computers", "region": "North", "quantity": 3, "unit_price": 1450.0, "revenue": 4350.0},
                {"order_id": "ORD-1002", "date": "2026-01-05", "product": "Wireless Mouse", "category": "Accessories", "region": "South", "quantity": 15, "unit_price": 35.0, "revenue": 525.0},
            ]
        )

    catalog_df = pd.DataFrame(
        [
            {"product": "Laptop Pro 15", "category": "Computers", "unit_price": 1450.0, "target_units": 20},
            {"product": "27-inch 4K Monitor", "category": "Displays", "unit_price": 420.0, "target_units": 18},
            {"product": "Noise-Canceling Headset", "category": "Audio", "unit_price": 240.0, "target_units": 20},
            {"product": "USB-C Dock", "category": "Accessories", "unit_price": 180.0, "target_units": 25},
            {"product": "Mechanical Keyboard", "category": "Accessories", "unit_price": 120.0, "target_units": 25},
            {"product": "Wireless Mouse", "category": "Accessories", "unit_price": 35.0, "target_units": 50},
        ]
    )

    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        sales_df.to_excel(writer, sheet_name="Sales_Data", index=False)
        catalog_df.to_excel(writer, sheet_name="Product_Catalog", index=False)

    return xlsx_path


def list_recent_generated_files(limit: int = 12) -> list[dict[str, Any]]:
    """Return actual generated .xlsx, .md, and .html files in outputs/ sorted newest first."""
    if not OUTPUTS_DIR.exists():
        return []
    allowed = {".xlsx", ".md", ".html"}
    files = [
        p for p in OUTPUTS_DIR.rglob("*")
        if p.is_file() and p.suffix.lower() in allowed
    ]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    results: list[dict[str, Any]] = []
    for p in files[:limit]:
        stat = p.stat()
        results.append(
            {
                "name": p.name,
                "type": p.suffix.lower().lstrip(".").upper(),
                "size_kb": round(stat.st_size / 1024.0, 1),
                "path": str(p),
                "modified": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            }
        )
    return results
