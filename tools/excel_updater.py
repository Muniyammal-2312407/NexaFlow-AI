"""Excel Workbook Updater tool preserving original sheets and adding a formatted Summary sheet."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from config import ALLOWED_WORKSPACE_ROOTS, SAMPLE_DATA_DIR, WORKBOOKS_DIR
from safety.permissions import SafetyViolationError, ensure_within_workspace
from safety.validator import validate_existing_file
from utils.helpers import generate_id, to_json_safe, utc_now_iso


def _build_summary_rows(
    source_name: str,
    analysis_data: dict[str, Any],
) -> list[list[Any]]:
    """Create structured rows to populate the new Summary worksheet."""
    metrics = analysis_data.get("sales_metrics", {})
    top = metrics.get("top_selling_product", {})
    rows: list[list[Any]] = [
        ["TaskPilot AI — Automated Workbook Summary", "", "", ""],
        ["Generated At", utc_now_iso(), "Source File", source_name],
        ["", "", "", ""],
        ["KEY METRICS", "VALUE", "DETAILS", ""],
        ["Primary Worksheet", analysis_data.get("primary_worksheet", "Original_Data"), "", ""],
        ["Total Rows", analysis_data.get("row_count", 0), "Columns", analysis_data.get("column_count", 0)],
        ["Missing Values", analysis_data.get("total_missing_values", 0), "Rows With Missing", analysis_data.get("rows_with_missing", 0)],
        ["Duplicate Records", analysis_data.get("duplicate_count", 0), "", ""],
    ]

    if "total_revenue" in metrics:
        rows.extend(
            [
                ["Total Revenue", float(metrics["total_revenue"]), "Currency", "USD"],
                ["Average Sale", float(metrics["average_sales"]), "Median Sale", float(metrics.get("median_sales", 0.0))],
                ["Maximum Single Sale", float(metrics.get("max_single_sale", 0.0)), "Minimum Single Sale", float(metrics.get("min_single_sale", 0.0))],
            ]
        )
    if top:
        rows.append(
            [
                "Top-Selling Product",
                str(top.get("product", "N/A")),
                "Revenue",
                float(top.get("revenue", 0.0)),
            ]
        )

    missing_by_col = analysis_data.get("missing_by_column", {})
    if missing_by_col:
        rows.extend([["", "", "", ""], ["MISSING VALUES BY COLUMN", "MISSING COUNT", "", ""]])
        for col, cnt in missing_by_col.items():
            rows.append([str(col), int(cnt), "", ""])

    prod_breakdown = metrics.get("product_breakdown", [])
    if prod_breakdown:
        rows.extend([["", "", "", ""], ["PRODUCT PERFORMANCE", "TOTAL REVENUE", "UNITS", "TRANSACTIONS"]])
        for item in prod_breakdown[:15]:
            prod_name = next(
                (v for k, v in item.items() if "product" in k.lower() or "item" in k.lower()),
                "Item",
            )
            rows.append(
                [
                    str(prod_name),
                    round(float(item.get("total_revenue", 0.0)), 2),
                    item.get("total_units", ""),
                    int(item.get("transactions", 0)),
                ]
            )

    return rows


def preview_workbook_update(
    file_path: str | Path | None = None,
    analysis_data: dict[str, Any] | None = None,
    output_dir: str | Path = WORKBOOKS_DIR,
    task_id: str | None = None,
    allowed_roots: tuple[Path, ...] = ALLOWED_WORKSPACE_ROOTS,
) -> dict[str, Any]:
    """Prepare a non-destructive preview of the proposed updated Excel workbook."""
    target_src = file_path or (SAMPLE_DATA_DIR / "sample_sales.xlsx")
    resolved_src = ensure_within_workspace(target_src, allowed_roots=allowed_roots, allow_write=False)
    validate_existing_file(resolved_src, allowed_extensions={".xlsx", ".csv"})

    resolved_out_dir = ensure_within_workspace(output_dir, allowed_roots=allowed_roots, allow_write=True)
    tid = task_id or generate_id("wb")
    target_out = resolved_out_dir / f"{resolved_src.stem}_updated_{tid}.xlsx"

    if target_out.resolve() == resolved_src.resolve():
        raise SafetyViolationError("Refusing to overwrite original uploaded workbook.")

    preserved_sheets: list[str]
    if resolved_src.suffix.lower() == ".xlsx":
        wb = openpyxl.load_workbook(resolved_src, read_only=True, data_only=True)
        try:
            preserved_sheets = list(wb.sheetnames)
        finally:
            wb.close()
    else:
        preserved_sheets = ["Original_Data"]

    data_for_summary = analysis_data or {}
    if not data_for_summary:
        # Compute lightweight profile if caller invoked updater directly without prior analyzer output
        if resolved_src.suffix.lower() == ".xlsx":
            from tools.excel_analyzer import run_excel_analyzer

            data_for_summary = run_excel_analyzer(resolved_src, allowed_roots=allowed_roots)["data"]
        else:
            from tools.csv_analyzer import run_csv_analyzer

            data_for_summary = run_csv_analyzer(resolved_src, allowed_roots=allowed_roots)["data"]

    summary_rows = _build_summary_rows(resolved_src.name, data_for_summary)

    return {
        "source_file": str(resolved_src),
        "target_output_file": str(target_out),
        "preserved_worksheets": preserved_sheets,
        "new_worksheet": "Summary",
        "summary_preview_rows": [
            {"col_a": r[0], "col_b": r[1], "col_c": r[2], "col_d": r[3]}
            for r in summary_rows[:18]
        ],
        "summary_rows_raw": summary_rows,
        "preserves_original_file": True,
    }


def execute_approved_workbook_update(
    source_file: str | Path,
    target_output_file: str | Path,
    summary_rows_raw: list[list[Any]],
    approved: bool,
    allowed_roots: tuple[Path, ...] = ALLOWED_WORKSPACE_ROOTS,
) -> dict[str, Any]:
    """Create the new updated Excel workbook preserving all original sheets + Summary sheet."""
    if not approved:
        raise SafetyViolationError(
            "Workbook update rejected: explicit human approval is required before writing updated workbook."
        )

    src = ensure_within_workspace(source_file, allowed_roots=allowed_roots, allow_write=False)
    dst = ensure_within_workspace(target_output_file, allowed_roots=allowed_roots, allow_write=True)
    if src.resolve() == dst.resolve():
        raise SafetyViolationError("Safety violation: cannot overwrite original source file.")

    dst.parent.mkdir(parents=True, exist_ok=True)

    if src.suffix.lower() == ".xlsx":
        wb = openpyxl.load_workbook(src)
        preserved = [s for s in wb.sheetnames if s != "Summary"]
        if "Summary" in wb.sheetnames:
            del wb["Summary"]
    else:
        df = pd.read_csv(src)
        wb = openpyxl.Workbook()
        ws_orig = wb.active
        ws_orig.title = "Original_Data"
        ws_orig.append(list(df.columns))
        for rec in df.where(pd.notna(df), None).values.tolist():
            ws_orig.append(rec)
        preserved = ["Original_Data"]

    ws_sum = wb.create_sheet(title="Summary")
    header_fill = PatternFill(start_color="243B64", end_color="243B64", fill_type="solid")
    sub_fill = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")
    header_font = Font(name="Calibri", size=12, bold=True, color="FFFFFF")
    section_font = Font(name="Calibri", size=11, bold=True, color="243B64")
    thin_border = Border(
        left=Side(style="thin", color="E2E8F0"),
        right=Side(style="thin", color="E2E8F0"),
        top=Side(style="thin", color="E2E8F0"),
        bottom=Side(style="thin", color="E2E8F0"),
    )

    for row_idx, row_vals in enumerate(summary_rows_raw, start=1):
        ws_sum.append(row_vals)
        first_cell = str(row_vals[0]) if row_vals else ""
        is_title = row_idx == 1
        is_section = first_cell in {
            "KEY METRICS",
            "MISSING VALUES BY COLUMN",
            "PRODUCT PERFORMANCE",
        }
        for col_idx in range(1, 5):
            cell = ws_sum.cell(row=row_idx, column=col_idx)
            cell.border = thin_border
            cell.alignment = Alignment(vertical="center")
            if is_title or is_section:
                cell.fill = header_fill if is_title else sub_fill
                cell.font = header_font if is_title else section_font
            elif col_idx in (2, 4) and isinstance(cell.value, float):
                cell.number_format = "$#,##0.00"

    for col_idx in range(1, 5):
        max_len = 14
        for row_idx in range(1, len(summary_rows_raw) + 1):
            val = ws_sum.cell(row=row_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, min(42, len(str(val)) + 4))
        ws_sum.column_dimensions[get_column_letter(col_idx)].width = max_len

    wb.save(dst)
    final_sheets = list(wb.sheetnames)
    wb.close()

    return {
        "status": "success",
        "tool": "excel_updater",
        "summary": (
            f"Created updated workbook `{dst.name}` preserving {len(preserved)} original worksheet(s) "
            f"({', '.join(preserved)}) and adding formatted `Summary` worksheet."
        ),
        "data": to_json_safe(
            {
                "source_file": str(src),
                "updated_workbook_path": str(dst),
                "preserved_worksheets": preserved,
                "worksheets": final_sheets,
                "summary_rows_written": len(summary_rows_raw),
            }
        ),
        "charts": [],
        "artifacts": [
            {
                "label": "Download Updated Excel Workbook (.xlsx)",
                "path": str(dst),
                "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            }
        ],
    }


def run_excel_updater(
    file_path: str | Path | None = None,
    analysis_data: dict[str, Any] | None = None,
    dry_run: bool = True,
    approved: bool = False,
    output_dir: str | Path = WORKBOOKS_DIR,
    task_id: str | None = None,
    allowed_roots: tuple[Path, ...] = ALLOWED_WORKSPACE_ROOTS,
    **_: Any,
) -> dict[str, Any]:
    """Preview or execute a non-destructive Excel workbook update with Summary sheet."""
    preview = preview_workbook_update(
        file_path=file_path,
        analysis_data=analysis_data,
        output_dir=output_dir,
        task_id=task_id,
        allowed_roots=allowed_roots,
    )

    if dry_run or not approved:
        return {
            "status": "pending_approval",
            "tool": "excel_updater",
            "summary": (
                f"Safety Gate: Staged new updated workbook `{Path(preview['target_output_file']).name}` "
                f"preserving {len(preview['preserved_worksheets'])} sheet(s) + new `Summary` sheet. "
                "Original file will NOT be modified. Awaiting user approval."
            ),
            "data": to_json_safe(
                {
                    **preview,
                    "requires_approval": True,
                }
            ),
            "charts": [],
            "artifacts": [],
        }

    return execute_approved_workbook_update(
        source_file=preview["source_file"],
        target_output_file=preview["target_output_file"],
        summary_rows_raw=preview["summary_rows_raw"],
        approved=True,
        allowed_roots=allowed_roots,
    )
