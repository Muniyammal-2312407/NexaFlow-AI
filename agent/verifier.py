"""Verification layer ensuring tool outputs are real, complete, and consistent."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agent.memory import AgentMemory
from agent.planner import ExecutionPlan


@dataclass
class VerificationResult:
    """Structured result of verifying task execution outputs."""

    passed: bool
    status: str  # PASSED | PARTIAL | FAILED | AWAITING_APPROVAL
    checks: list[dict[str, Any]] = field(default_factory=list)
    summary: str = ""


class ResultVerifier:
    """Verifies that executed tool steps produced genuine, non-empty, accurate outputs."""

    def verify(
        self,
        plan: ExecutionPlan,
        memory: AgentMemory,
        awaiting_approval: bool = False,
    ) -> VerificationResult:
        checks: list[dict[str, Any]] = []

        if awaiting_approval:
            staged_msg = "Pending human approval gate."
            has_staged = False
            if "excel_updater" in memory.tool_outputs and memory.tool_outputs["excel_updater"].get("requires_approval"):
                has_staged = True
                staged_msg = (
                    f"Updated workbook staged (`{Path(memory.tool_outputs['excel_updater'].get('target_output_file', '')).name}`)."
                )
            if "file_organizer" in memory.tool_outputs and memory.tool_outputs["file_organizer"].get("requires_approval"):
                moves = memory.tool_outputs["file_organizer"].get("proposed_moves", [])
                has_staged = len(moves) > 0
                staged_msg = f"{len(moves)} proposed file move(s) staged for user approval."

            checks.append(
                {
                    "check": "Safety approval gate active",
                    "passed": has_staged,
                    "detail": staged_msg,
                }
            )
            return VerificationResult(
                passed=True,
                status="AWAITING_APPROVAL",
                checks=checks,
                summary="Execution paused safely at human approval gate prior to file modification.",
            )

        # 1. Check all steps completed without failure
        failed_steps = [s for s in memory.step_results if s["status"] == "FAILED"]
        checks.append(
            {
                "check": "All planned steps succeeded",
                "passed": len(failed_steps) == 0 and len(memory.step_results) == len(plan.steps),
                "detail": f"{len(memory.step_results) - len(failed_steps)}/{len(plan.steps)} steps succeeded.",
            }
        )

        # 2. Verify CSV / Excel Analyzer outputs if used
        for analyzer_name in ("excel_analyzer", "csv_analyzer"):
            if analyzer_name in plan.tools_selected:
                tab_out = memory.tool_outputs.get(analyzer_name, {})
                has_rows = tab_out.get("row_count", 0) > 0
                checks.append(
                    {
                        "check": f"{analyzer_name} parsed dataset with valid rows",
                        "passed": has_rows,
                        "detail": f"Rows: {tab_out.get('row_count', 0)}, Missing: {tab_out.get('total_missing_values', 0)}, Duplicates: {tab_out.get('duplicate_count', 0)}",
                    }
                )
                metrics = tab_out.get("sales_metrics", {})
                if metrics:
                    checks.append(
                        {
                            "check": "Sales & product metrics calculated",
                            "passed": "total_revenue" in metrics or "top_selling_product" in metrics,
                            "detail": (
                                f"Total Revenue=${metrics.get('total_revenue', 0):,.2f}"
                                if "total_revenue" in metrics
                                else "Metrics computed"
                            ),
                        }
                    )

        # 3. Verify Excel Updater output if used
        if "excel_updater" in plan.tools_selected:
            wb_out = memory.tool_outputs.get("excel_updater", {})
            wb_path = wb_out.get("updated_workbook_path")
            # Check final location if moved by file_organizer
            if wb_path and not Path(wb_path).exists():
                for art in memory.artifacts:
                    if str(art.get("path", "")).endswith(".xlsx") and Path(art["path"]).exists():
                        wb_path = art["path"]
                        break
            wb_exists = bool(wb_path) and Path(wb_path).exists()
            checks.append(
                {
                    "check": "Updated Excel workbook saved with Summary sheet",
                    "passed": wb_exists and "Summary" in wb_out.get("worksheets", []),
                    "detail": f"Path={wb_path}, Sheets={wb_out.get('worksheets', [])}",
                }
            )

        # 4. Verify Text Summarizer outputs if used
        if "text_summarizer" in plan.tools_selected:
            txt_out = memory.tool_outputs.get("text_summarizer", {})
            has_summary = bool(txt_out.get("executive_summary")) and bool(txt_out.get("key_points"))
            checks.append(
                {
                    "check": "Text summary & key points generated",
                    "passed": has_summary,
                    "detail": f"Extracted {len(txt_out.get('key_points', []))} key point(s).",
                }
            )

        # 5. Verify Calculator outputs if used
        if "calculator" in plan.tools_selected:
            calc_out = memory.tool_outputs.get("calculator", {})
            checks.append(
                {
                    "check": "Mathematical expression evaluated",
                    "passed": "result" in calc_out,
                    "detail": f"Result = {calc_out.get('result')}",
                }
            )

        # 6. Verify Report Generator artifacts exist on disk (checking moved artifact paths too)
        if "report_generator" in plan.tools_selected:
            rpt_out = memory.tool_outputs.get("report_generator", {})
            md_path = rpt_out.get("markdown_path")
            html_path = rpt_out.get("html_path")
            for art in memory.artifacts:
                p = str(art.get("path", ""))
                if p.endswith(".md") and Path(p).exists():
                    md_path = p
                elif p.endswith(".html") and Path(p).exists():
                    html_path = p
            md_exists = bool(md_path) and Path(md_path).exists()
            html_exists = bool(html_path) and Path(html_path).exists()
            checks.append(
                {
                    "check": "Report files written and verified on disk",
                    "passed": md_exists and html_exists,
                    "detail": f"Markdown={md_exists}, HTML={html_exists}",
                }
            )

        # 7. Verify File Verification Tool if used
        if "file_verifier" in plan.tools_selected:
            fv_out = memory.tool_outputs.get("file_verifier", {})
            checks.append(
                {
                    "check": "File Verification Tool passed all disk checks",
                    "passed": bool(fv_out.get("all_passed")),
                    "detail": f"{fv_out.get('verified_count', 0)}/{fv_out.get('total_checked', 0)} file(s) verified.",
                }
            )

        all_passed = all(c["passed"] for c in checks) and len(checks) > 0
        status = "PASSED" if all_passed else ("FAILED" if failed_steps else "PARTIAL")
        summary = (
            "All verification checks passed against real tool outputs."
            if all_passed
            else "One or more verification checks did not pass."
        )
        return VerificationResult(passed=all_passed, status=status, checks=checks, summary=summary)
