"""Tests for Excel tools, File Verifier, and existing TaskPilot AI tools."""

import hashlib
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from config import SAMPLE_DATA_DIR, UPLOADS_DIR
from safety.validator import ValidationError, validate_file_upload
from tools.calculator import run_calculator
from tools.csv_analyzer import run_csv_analyzer
from tools.excel_analyzer import run_excel_analyzer
from tools.excel_updater import run_excel_updater
from tools.file_organizer import run_file_organizer
from tools.file_verifier import run_file_verifier
from tools.report_generator import run_report_generator
from tools.text_summarizer import run_text_summarizer
from utils.helpers import ensure_sample_sales_workbook


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_csv_analyzer_detects_revenue_missing_and_duplicates() -> None:
    res = run_csv_analyzer(file_path=SAMPLE_DATA_DIR / "sample_sales.csv")
    assert res["status"] == "success"
    data = res["data"]
    assert data["row_count"] == 21
    assert data["total_missing_values"] == 3
    assert data["duplicate_count"] == 1
    metrics = data["sales_metrics"]
    assert metrics["total_revenue"] == 39305.0
    assert metrics["top_selling_product"]["product"] == "Laptop Pro 15"
    assert len(res["charts"]) >= 2


def test_csv_upload_and_analysis_in_workspace() -> None:
    test_csv = UPLOADS_DIR / "_pytest_upload_sales.csv"
    try:
        test_csv.write_text(
            "product,quantity,unit_price,revenue\nWidget A,2,50,100\nWidget B,3,100,300\nWidget A,2,50,100\n",
            encoding="utf-8",
        )
        res = run_csv_analyzer(file_path=test_csv)
        assert res["data"]["row_count"] == 3
        assert res["data"]["duplicate_count"] == 1
        assert res["data"]["sales_metrics"]["total_revenue"] == 500.0
        assert res["data"]["sales_metrics"]["top_selling_product"]["product"] == "Widget B"
    finally:
        if test_csv.exists():
            test_csv.unlink()


def test_excel_upload_multiple_worksheets_and_analysis() -> None:
    assert validate_file_upload("quarterly_sales.xlsx", 4096) == "quarterly_sales.xlsx"
    xlsx_path = ensure_sample_sales_workbook(force=False)
    res = run_excel_analyzer(file_path=xlsx_path)
    assert res["status"] == "success"
    data = res["data"]
    assert data["worksheet_count"] == 2
    assert set(data["worksheet_names"]) == {"Sales_Data", "Product_Catalog"}
    assert data["primary_worksheet"] == "Sales_Data"
    assert data["row_count"] == 21
    assert data["total_missing_values"] == 3
    assert data["duplicate_count"] == 1
    assert data["sales_metrics"]["total_revenue"] == 39305.0
    assert data["sales_metrics"]["max_single_sale"] == 5800.0
    assert data["sales_metrics"]["min_single_sale"] == 420.0
    assert data["sales_metrics"]["top_selling_product"]["product"] == "Laptop Pro 15"


def test_excel_updater_preserves_original_and_adds_summary_sheet(tmp_path: Path) -> None:
    # Create an uploaded multi-sheet workbook inside tmp_path
    orig_wb = tmp_path / "sales_input.xlsx"
    with pd.ExcelWriter(orig_wb, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"product": "Alpha", "quantity": 2, "revenue": 400.0},
                {"product": "Beta", "quantity": 5, "revenue": 1500.0},
            ]
        ).to_excel(writer, sheet_name="Orders", index=False)
        pd.DataFrame([{"region": "North", "target": 2000}]).to_excel(writer, sheet_name="Targets", index=False)

    orig_hash = _sha256(orig_wb)
    analysis = run_excel_analyzer(file_path=orig_wb, allowed_roots=(tmp_path,))["data"]

    # Dry run must stage approval without creating output file
    preview = run_excel_updater(
        file_path=orig_wb,
        analysis_data=analysis,
        dry_run=True,
        output_dir=tmp_path / "out",
        task_id="t1",
        allowed_roots=(tmp_path,),
    )
    assert preview["status"] == "pending_approval"
    assert not Path(preview["data"]["target_output_file"]).exists()

    # Approved run creates new workbook preserving Orders + Targets + new Summary
    updated = run_excel_updater(
        file_path=orig_wb,
        analysis_data=analysis,
        dry_run=False,
        approved=True,
        output_dir=tmp_path / "out",
        task_id="t1",
        allowed_roots=(tmp_path,),
    )
    assert updated["status"] == "success"
    out_path = Path(updated["data"]["updated_workbook_path"])
    assert out_path.exists()
    assert out_path.resolve() != orig_wb.resolve()
    assert _sha256(orig_wb) == orig_hash  # Original file preserved bit-for-bit

    wb = openpyxl.load_workbook(out_path, read_only=True)
    try:
        assert wb.sheetnames == ["Orders", "Targets", "Summary"]
    finally:
        wb.close()

    # File Verifier validates the workbook & Summary sheet
    ver = run_file_verifier(
        file_paths=[out_path],
        require_summary_sheet=True,
        allowed_roots=(tmp_path,),
    )
    assert ver["status"] == "success"
    assert ver["data"]["all_passed"] is True


def test_text_summarizer_extracts_points() -> None:
    res = run_text_summarizer(
        file_path=SAMPLE_DATA_DIR / "sample_notes.txt",
        ai_provider="local",
    )
    assert res["status"] == "success"
    data = res["data"]
    assert data["word_count"] > 50
    assert len(data["key_points"]) >= 3
    assert data["executive_summary"]


def test_calculator_safe_operations_and_validation() -> None:
    assert run_calculator("(100 + 250) * 2")["data"]["result"] == 700
    assert run_calculator("sqrt(144) + 8")["data"]["result"] == 20

    with pytest.raises(ValidationError):
        run_calculator("10 / 0")

    with pytest.raises(ValidationError):
        run_calculator("__import__('os').system('dir')")


def test_file_organizer_preview_and_approved_execution(tmp_path: Path) -> None:
    work_dir = tmp_path / "org_test"
    work_dir.mkdir()
    (work_dir / "sales.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (work_dir / "notes.txt").write_text("hello", encoding="utf-8")

    preview = run_file_organizer(
        directory_path=work_dir,
        dry_run=True,
        allowed_roots=(tmp_path,),
    )
    assert preview["status"] == "pending_approval"
    assert len(preview["data"]["proposed_moves"]) == 2
    assert (work_dir / "sales.csv").exists()

    executed = run_file_organizer(
        directory_path=work_dir,
        dry_run=False,
        approved=True,
        allowed_roots=(tmp_path,),
    )
    assert executed["status"] == "success"
    assert executed["data"]["moved_count"] == 2
    assert (work_dir / "Data" / "sales.csv").exists()
    assert (work_dir / "Documents" / "notes.txt").exists()


def test_report_generator_creates_md_and_html(tmp_path: Path) -> None:
    csv_res = run_csv_analyzer(file_path=SAMPLE_DATA_DIR / "sample_sales.csv")
    rpt = run_report_generator(
        task_id="test_rpt_001",
        user_request="Analyze sample sales",
        context_data={"csv_analyzer": csv_res["data"]},
        charts=csv_res["charts"],
        output_dir=tmp_path,
        allowed_roots=(tmp_path,),
    )
    assert rpt["status"] == "success"
    md_path = Path(rpt["data"]["markdown_path"])
    html_path = Path(rpt["data"]["html_path"])
    assert md_path.exists() and md_path.stat().st_size > 100
    assert html_path.exists() and html_path.stat().st_size > 200
