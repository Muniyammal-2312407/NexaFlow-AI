"""Excel Analyzer tool reading multi-sheet .xlsx workbooks with openpyxl and Pandas."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd

from config import ALLOWED_WORKSPACE_ROOTS, SAMPLE_DATA_DIR
from safety.permissions import ensure_within_workspace
from safety.validator import validate_existing_file
from tools.tabular_utils import analyze_dataframe
from utils.helpers import to_json_safe


def _pick_primary_sheet(sheets: dict[str, pd.DataFrame]) -> str:
    """Select the primary sales/data worksheet from a multi-sheet workbook."""
    best_name = next(iter(sheets.keys()))
    best_score = -1
    for name, frame in sheets.items():
        if frame.empty:
            continue
        cols_low = " ".join(str(c).lower() for c in frame.columns)
        score = len(frame)
        if any(k in cols_low for k in ("revenue", "sales", "amount", "product", "order")):
            score += 10000
        if name.lower() == "summary":
            score -= 5000
        if score > best_score:
            best_score = score
            best_name = name
    return best_name


def run_excel_analyzer(
    file_path: str | Path | None = None,
    sheet_name: str | None = None,
    allowed_roots: tuple[Path, ...] = ALLOWED_WORKSPACE_ROOTS,
    **_: Any,
) -> dict[str, Any]:
    """Read an .xlsx workbook (all sheets), inspect structure, compute metrics, and generate charts."""
    target = file_path or (SAMPLE_DATA_DIR / "sample_sales.xlsx")
    resolved = ensure_within_workspace(target, allowed_roots=allowed_roots, allow_write=False)
    validate_existing_file(resolved, allowed_extensions={".xlsx"})

    # Read workbook metadata via openpyxl (read-only, never modifies source)
    wb = openpyxl.load_workbook(resolved, read_only=True, data_only=True)
    try:
        worksheet_names = list(wb.sheetnames)
    finally:
        wb.close()

    if not worksheet_names:
        raise ValueError(f"Workbook '{resolved.name}' contains no worksheets.")

    all_sheets: dict[str, pd.DataFrame] = pd.read_excel(
        resolved, sheet_name=None, engine="openpyxl"
    )

    if sheet_name and sheet_name in all_sheets:
        primary_sheet = sheet_name
    else:
        primary_sheet = _pick_primary_sheet(all_sheets)

    primary_df = all_sheets[primary_sheet]
    primary_data, charts = analyze_dataframe(primary_df, source_name=f"{resolved.name}:{primary_sheet}")

    # Profile every worksheet
    worksheets_info: list[dict[str, Any]] = []
    workbook_total_missing = 0
    workbook_total_duplicates = 0
    workbook_total_rows = 0

    for ws_name in worksheet_names:
        ws_df = all_sheets.get(ws_name, pd.DataFrame())
        ws_missing = int(ws_df.isna().sum().sum()) if not ws_df.empty else 0
        ws_dups = int(ws_df.duplicated().sum()) if not ws_df.empty else 0
        workbook_total_missing += ws_missing
        workbook_total_duplicates += ws_dups
        workbook_total_rows += int(ws_df.shape[0])
        worksheets_info.append(
            {
                "worksheet": ws_name,
                "is_primary": ws_name == primary_sheet,
                "row_count": int(ws_df.shape[0]),
                "column_count": int(ws_df.shape[1]),
                "columns": [str(c) for c in ws_df.columns.tolist()],
                "dtypes": {str(c): str(dt) for c, dt in ws_df.dtypes.items()},
                "missing_values": ws_missing,
                "duplicate_rows": ws_dups,
                "preview_rows": ws_df.head(5).to_dict(orient="records"),
            }
        )

    sales_metrics = primary_data.get("sales_metrics", {})
    summary_parts = [
        f"Analyzed Excel workbook `{resolved.name}` ({len(worksheet_names)} worksheet(s): {', '.join(worksheet_names)}).",
        f"Primary sheet `{primary_sheet}` has {primary_data['row_count']} rows × {primary_data['column_count']} columns.",
        f"Detected **{primary_data['total_missing_values']}** missing value(s) and **{primary_data['duplicate_count']}** duplicate row(s) in `{primary_sheet}`.",
    ]
    if "total_revenue" in sales_metrics:
        summary_parts.append(
            f"Total revenue: **${sales_metrics['total_revenue']:,.2f}** "
            f"(avg: **${sales_metrics['average_sales']:,.2f}**, "
            f"min: **${sales_metrics['min_single_sale']:,.2f}**, "
            f"max: **${sales_metrics['max_single_sale']:,.2f}**)."
        )
    if "top_selling_product" in sales_metrics:
        top = sales_metrics["top_selling_product"]
        summary_parts.append(
            f"Top-selling product: **{top['product']}** (${top['revenue']:,.2f} revenue)."
        )

    merged_data = dict(primary_data)
    merged_data.update(
        {
            "file_name": resolved.name,
            "file_path": str(resolved),
            "file_size_bytes": resolved.stat().st_size,
            "worksheet_count": len(worksheet_names),
            "worksheet_names": worksheet_names,
            "primary_worksheet": primary_sheet,
            "worksheets": worksheets_info,
            "workbook_total_rows": workbook_total_rows,
            "workbook_total_missing": workbook_total_missing,
            "workbook_total_duplicates": workbook_total_duplicates,
        }
    )

    return {
        "status": "success",
        "tool": "excel_analyzer",
        "summary": " ".join(summary_parts),
        "data": to_json_safe(merged_data),
        "charts": charts,
        "artifacts": [],
    }
