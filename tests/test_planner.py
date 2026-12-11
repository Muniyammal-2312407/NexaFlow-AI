"""Tests for TaskPlanner and ToolRegistry."""

from agent.planner import TaskPlanner
from config import SAMPLE_DATA_DIR
from tools.registry import ToolRegistry


def test_planner_sales_demo_prompt() -> None:
    planner = TaskPlanner()
    plan = planner.create_plan(
        "Analyze the sales dataset, calculate total revenue, identify missing values, "
        "find the top-selling product and generate a report.",
        ai_provider="local",
    )
    assert plan.planner_mode.startswith("Local Deterministic Mode")
    assert "csv_analyzer" in plan.tools_selected
    assert "report_generator" in plan.tools_selected
    assert "calculator" not in plan.tools_selected
    assert plan.steps[0].tool_name == "csv_analyzer"
    assert plan.steps[-1].tool_name == "report_generator"


def test_planner_file_organizer_enforces_dry_run() -> None:
    planner = TaskPlanner()
    plan = planner.create_plan("Organize files into categories", ai_provider="local")
    assert plan.tools_selected == ["file_organizer"]
    assert plan.steps[0].arguments.get("dry_run") is True


def test_planner_text_summarizer_and_calculator() -> None:
    planner = TaskPlanner()
    p_txt = planner.create_plan(
        "Summarize sample_notes.txt",
        attached_file_path=SAMPLE_DATA_DIR / "sample_notes.txt",
        ai_provider="local",
    )
    assert "text_summarizer" in p_txt.tools_selected

    p_calc = planner.create_plan("Calculate (150 * 4) + sqrt(144)", ai_provider="local")
    assert "calculator" in p_calc.tools_selected
    assert "150 * 4" in p_calc.steps[0].arguments["expression"]


def test_registry_lists_expected_tools() -> None:
    registry = ToolRegistry()
    names = {t.name for t in registry.list_tools()}
    assert names == {
        "csv_analyzer",
        "excel_analyzer",
        "excel_updater",
        "text_summarizer",
        "file_organizer",
        "report_generator",
        "calculator",
        "file_verifier",
    }
    for spec in registry.list_tools():
        assert spec.description
        assert isinstance(spec.input_schema, dict)
        assert isinstance(spec.permissions, tuple)


def test_planner_excel_autopilot_full_workflow() -> None:
    planner = TaskPlanner()
    plan = planner.create_plan(
        "Analyze this sales Excel sheet, calculate total revenue, identify the best-selling product, "
        "find missing and duplicate records, update the workbook with a summary sheet, "
        "generate a report and organize the output files.",
        ai_provider="local",
    )
    assert plan.tools_selected == [
        "excel_analyzer",
        "excel_updater",
        "report_generator",
        "file_organizer",
        "file_verifier",
    ]
    assert plan.steps[1].arguments.get("dry_run") is True
    assert plan.steps[3].arguments.get("dry_run") is True
