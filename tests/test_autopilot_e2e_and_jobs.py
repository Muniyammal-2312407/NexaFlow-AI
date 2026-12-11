"""Tests for Track 1 Autopilot E2E workflow, persistent memory, background jobs, recovery, and deduplication."""

import shutil
from pathlib import Path

import openpyxl
import pytest

from agent.executor import AgentExecutor
from agent.job_manager import BackgroundJobManager
from config import OUTPUTS_DIR, SAMPLE_DATA_DIR
from database.jobs import JobRepository
from database.memory_store import PersistentMemoryStore
from safety.validator import ValidationError


def test_autopilot_excel_e2e_with_two_approvals_and_verification(tmp_path: Path) -> None:
    db_file = tmp_path / "autopilot_e2e.db"
    executor = AgentExecutor(db_path=db_file)
    orig_xlsx = SAMPLE_DATA_DIR / "sample_sales.xlsx"
    orig_bytes = orig_xlsx.read_bytes()

    prompt = (
        "Analyze this sales Excel sheet, calculate total revenue, identify the best-selling product, "
        "find missing and duplicate records, update the workbook with a summary sheet, "
        "generate a report and organize the output files."
    )

    # Phase 1: Analyze Excel -> stage Excel Updater approval
    res1 = executor.run_task(prompt, attached_file_path=orig_xlsx, ai_provider="local")
    assert res1.status == "AWAITING_APPROVAL"
    assert res1.pending_approval_details["action_type"] == "excel_workbook_update"
    assert "excel_analyzer" in res1.memory.tool_outputs
    assert res1.memory.tool_outputs["excel_analyzer"]["sales_metrics"]["total_revenue"] == 39305.0

    run_dir = Path(res1.memory.run_output_dir)
    try:
        # Phase 2: Approve Excel Updater -> creates workbook -> generates reports -> stages File Organizer approval
        out2 = executor.resolve_approval(res1.pending_approval_id, approved=True, reason="Approve workbook")
        assert out2["status"] == "executed"
        res2 = out2["resumed_result"]
        assert res2.status == "AWAITING_APPROVAL"
        assert res2.pending_approval_details["action_type"] == "file_organizer_move"

        # Phase 3: Approve File Organizer -> moves .xlsx, .md, .html into subfolders -> runs file_verifier -> COMPLETED
        out3 = executor.resolve_approval(res2.pending_approval_id, approved=True, reason="Approve output organization")
        assert out3["status"] == "executed"
        res3 = out3["resumed_result"]
        assert res3.status == "COMPLETED"
        assert res3.verification.passed is True
        assert res3.verification.status == "PASSED"
        assert res3.memory.tool_outputs["file_verifier"]["all_passed"] is True
        assert res3.memory.tool_outputs["file_verifier"]["verified_count"] == 3

        # Verify moved artifact paths actually exist and workbook has Summary + preserved sheets
        xlsx_artifacts = [a["path"] for a in res3.memory.artifacts if str(a["path"]).endswith(".xlsx")]
        assert len(xlsx_artifacts) == 1
        final_xlsx = Path(xlsx_artifacts[0])
        assert final_xlsx.exists()
        assert final_xlsx.parent.name == "Data"

        wb = openpyxl.load_workbook(final_xlsx, read_only=True)
        try:
            assert wb.sheetnames == ["Sales_Data", "Product_Catalog", "Summary"]
        finally:
            wb.close()

        # Verify original sample_sales.xlsx remained completely untouched
        assert orig_xlsx.read_bytes() == orig_bytes
    finally:
        if run_dir.exists():
            shutil.rmtree(run_dir, ignore_errors=True)


def test_persistent_memory_across_sessions_and_user_isolation(tmp_path: Path) -> None:
    db_file = tmp_path / "memory_test.db"
    store1 = PersistentMemoryStore(db_path=db_file)
    store1.set_preference("preferred_report_format", "HTML + Markdown", user_id="alice")
    store1.set_preference("preferred_report_format", "Markdown Only", user_id="bob")
    store1.record_task_outcome(
        task_id="task_m1",
        user_request="Analyze sales",
        tools_used=["excel_analyzer", "report_generator"],
        status="COMPLETED",
        summary="Done",
        user_id="alice",
    )

    with pytest.raises(ValueError):
        store1.set_preference("gemini_api_key", "secret123", user_id="alice")

    # Simulate app restart with a brand new PersistentMemoryStore instance
    store2 = PersistentMemoryStore(db_path=db_file)
    alice_snap = store2.get_memory_snapshot(user_id="alice")
    bob_snap = store2.get_memory_snapshot(user_id="bob")
    assert alice_snap["preferences"]["preferred_report_format"] == "HTML + Markdown"
    assert bob_snap["preferences"]["preferred_report_format"] == "Markdown Only"
    assert len(alice_snap["recent_outcomes"]) == 1
    assert len(bob_snap["recent_outcomes"]) == 0
    assert alice_snap["frequent_tools"][0]["tool"] in {"excel_analyzer", "report_generator"}

    # Clearing alice's memory must not delete bob's memory
    cleared = store2.clear_memory(user_id="alice")
    assert cleared >= 3
    assert store2.get_memory_snapshot(user_id="alice")["recent_outcomes"] == []
    assert store2.get_memory_snapshot(user_id="bob")["preferences"]["preferred_report_format"] == "Markdown Only"


def test_background_job_duplicate_prevention_and_interrupted_recovery(tmp_path: Path) -> None:
    db_file = tmp_path / "jobs_test.db"
    mgr = BackgroundJobManager(db_path=db_file)

    # 1. Submit async job with idempotency_key
    job1, is_dup1 = mgr.submit_job(
        user_request="Calculate (25 * 4) + 10",
        ai_provider="local",
        idempotency_key="unique-calc-001",
        run_async=True,
    )
    assert is_dup1 is False
    finished = mgr.wait_for_job(job1["job_id"], timeout=10.0)
    assert finished is not None
    assert finished["status"] == "COMPLETED"
    assert finished["progress_pct"] == 100

    # 2. Submitting the same idempotency_key again must NOT duplicate execution
    job2, is_dup2 = mgr.submit_job(
        user_request="Calculate (25 * 4) + 10",
        ai_provider="local",
        idempotency_key="unique-calc-001",
        run_async=True,
    )
    assert is_dup2 is True
    assert job2["job_id"] == job1["job_id"]

    # 3. Simulate an interrupted RUNNING job where step 1 already executed
    ex = AgentExecutor(db_path=db_file)
    prepared, _ = ex.prepare_job(
        user_request="Summarize sample_notes.txt and generate a report.",
        ai_provider="local",
    )
    # Execute only step 1 manually or simulate checkpoint at step 1
    job_repo = JobRepository(db_file)
    # Run step 1 via a quick test modification: mark step_1_text_summarizer already executed and status='RUNNING'
    snap = prepared["memory_snapshot"]
    snap["tool_outputs"]["text_summarizer"] = {
        "source": "sample_notes.txt",
        "method": "Local Extractive Summarizer (TF-Frequency)",
        "word_count": 120,
        "executive_summary": "Pre-checkpointed summary.",
        "key_points": ["Point 1"],
    }
    snap["step_results"] = [
        {
            "step_number": 1,
            "title": "Extract Key Points & Summarize Document",
            "tool": "text_summarizer",
            "status": "COMPLETED",
            "attempts": 1,
            "summary": "Pre-checkpointed step 1",
            "duration_ms": 10,
        }
    ]
    job_repo.update_progress(
        job_id=prepared["job_id"],
        status="RUNNING",
        current_step=1,
        total_steps=len(prepared["plan"]),
        completed_steps=snap["step_results"],
        memory_snapshot=snap,
        executed_actions=["step_1_text_summarizer"],
    )

    # Recover interrupted job — must execute ONLY step 2 (report_generator) and preserve step 1
    recovered = mgr.recover_interrupted_jobs(run_async=False)
    assert prepared["job_id"] in recovered
    after_rec = job_repo.get_job(prepared["job_id"])
    assert after_rec is not None
    assert after_rec["status"] == "COMPLETED"
    assert len(after_rec["completed_steps"]) == 2
    assert after_rec["completed_steps"][0]["summary"] == "Pre-checkpointed step 1"


def test_approval_cannot_be_executed_twice(tmp_path: Path) -> None:
    db_file = tmp_path / "double_approve.db"
    ex = AgentExecutor(db_path=db_file)
    res = ex.run_task(
        "Analyze this sales Excel sheet and update the workbook with a summary sheet.",
        attached_file_path=SAMPLE_DATA_DIR / "sample_sales.xlsx",
        ai_provider="local",
    )
    assert res.status == "AWAITING_APPROVAL"
    aid = res.pending_approval_id

    out = ex.resolve_approval(aid, approved=True)
    assert out["status"] == "executed"
    # Clean generated workbook from outputs/workbooks
    wb_path = Path(out["data"]["updated_workbook_path"])
    if wb_path.exists():
        wb_path.unlink()

    # Second call on the same approval ID must be rejected
    with pytest.raises(ValidationError):
        ex.resolve_approval(aid, approved=True)
