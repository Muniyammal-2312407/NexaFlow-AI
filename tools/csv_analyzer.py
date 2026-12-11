"""CSV Analyzer tool using shared tabular_utils (Pandas, NumPy, Plotly)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from config import ALLOWED_WORKSPACE_ROOTS, SAMPLE_DATA_DIR
from safety.permissions import ensure_within_workspace
from safety.validator import validate_existing_file
from tools.tabular_utils import analyze_dataframe
from utils.helpers import to_json_safe


def run_csv_analyzer(
    file_path: str | Path | None = None,
    allowed_roots: tuple[Path, ...] = ALLOWED_WORKSPACE_ROOTS,
    **_: Any,
) -> dict[str, Any]:
    """Read and analyze a CSV file, returning real stats, anomalies, metrics, and Plotly charts."""
    target = file_path or (SAMPLE_DATA_DIR / "sample_sales.csv")
    resolved = ensure_within_workspace(target, allowed_roots=allowed_roots, allow_write=False)
    validate_existing_file(resolved, allowed_extensions={".csv"})

    df = pd.read_csv(resolved)
    data, charts = analyze_dataframe(df, source_name=resolved.name)
    data["file_name"] = resolved.name
    data["file_path"] = str(resolved)
    data["file_size_bytes"] = resolved.stat().st_size

    sales_metrics = data.get("sales_metrics", {})
    summary_parts = [
        f"Analyzed `{resolved.name}` ({data['row_count']} rows × {data['column_count']} columns).",
        f"Detected **{data['total_missing_values']}** missing value(s) across {len(data['missing_by_column'])} column(s) and **{data['duplicate_count']}** duplicate row(s).",
    ]
    if "total_revenue" in sales_metrics:
        summary_parts.append(
            f"Total revenue: **${sales_metrics['total_revenue']:,.2f}** (avg sale: **${sales_metrics['average_sales']:,.2f}**)."
        )
    if "top_selling_product" in sales_metrics:
        top = sales_metrics["top_selling_product"]
        summary_parts.append(
            f"Top-selling product: **{top['product']}** (${top['revenue']:,.2f} revenue)."
        )

    return {
        "status": "success",
        "tool": "csv_analyzer",
        "summary": " ".join(summary_parts),
        "data": to_json_safe(data),
        "charts": charts,
        "artifacts": [],
    }
