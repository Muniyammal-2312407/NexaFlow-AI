"""End-to-end tests for AgentExecutor, retry logic, verification, and SQLite history."""

from pathlib import Path

from agent.executor import AgentExecutor
from database.history import HistoryRepository
from tools.registry import ToolRegistry, ToolSpec


def test_end_to_end_demo_scenario_and_sqlite_history(tmp_path: Path) -> None:
    db_file = tmp_path / "e2e_history.db"
    executor = AgentExecutor(db_path=db_file)

    result = executor.run_task(
        "Analyze the sales dataset, calculate total revenue, identify missing values, "
        "find the top-selling product and generate a report.",
        ai_provider="local",
    )

    assert result.status == "COMPLETED"
    assert result.verification.passed is True
    assert result.verification.status == "PASSED"
    assert "csv_analyzer" in result.memory.tool_outputs
    assert "report_generator" in result.memory.tool_outputs

    # Verify SQLite persistence
    repo = HistoryRepository(db_file)
    metrics = repo.get_dashboard_metrics()
    assert metrics["total_tasks"] == 1
    assert metrics["successful_tasks"] == 1
    assert metrics["failed_tasks"] == 0

    details = repo.get_task_details(result.task_id)
    assert details is not None
    assert details["status"] == "COMPLETED"
    assert len(details["steps"]) == 2
    assert len(details["logs"]) >= 4


def test_executor_retry_mechanism_recovers_transient_error(tmp_path: Path) -> None:
    db_file = tmp_path / "retry_test.db"
    attempts = {"count": 0}

    def flaky_calc(expression: str, **kwargs):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("Transient hiccup")
        return {
            "status": "success",
            "tool": "calculator",
            "summary": "Calculated 2 + 2 = 4",
            "data": {"expression": expression, "result": 4},
            "charts": [],
            "artifacts": [],
        }

    registry = ToolRegistry()
    registry._tools["calculator"] = ToolSpec(
        name="calculator",
        display_name="Flaky Calculator",
        description="Test retry",
        is_mutating=False,
        requires_approval=False,
        parameters={"expression": "expr"},
        handler=flaky_calc,
    )

    executor = AgentExecutor(db_path=db_file, registry=registry, max_retries=2)
    res = executor.run_task("Calculate 2 + 2", ai_provider="local")
    assert res.status == "COMPLETED"
    assert res.memory.step_results[0]["attempts"] == 2


def test_dashboard_analytics_queries_and_empty_state(tmp_path: Path) -> None:
    db_file = tmp_path / "dash_analytics.db"
    repo = HistoryRepository(db_file)

    # Empty DB returns honest zero metrics and empty series
    empty_m = repo.get_dashboard_metrics()
    assert empty_m["total_tasks"] == 0
    assert empty_m["success_rate_pct"] == 0.0
    assert empty_m["estimated_time_saved_minutes"] == 0.0
    assert repo.get_tasks_over_time() == []
    assert repo.get_tool_usage_distribution() == []
    assert repo.get_recent_activity_feed() == []

    # Run a real task and confirm real aggregated analytics
    ex = AgentExecutor(db_path=db_file)
    ex.run_task("Calculate (25 * 4) + 10", ai_provider="local")

    filled_m = repo.get_dashboard_metrics()
    assert filled_m["total_tasks"] == 1
    assert filled_m["successful_tasks"] == 1
    assert filled_m["success_rate_pct"] == 100.0
    assert filled_m["estimated_time_saved_minutes"] >= 0.0
    assert len(repo.get_tasks_over_time()) == 1
    assert repo.get_tool_usage_distribution()[0]["tool"] == "calculator"
    assert len(repo.get_recent_activity_feed()) == 1


def test_nexaflow_branding_and_logo_assets_exist() -> None:
    from config import APP_NAME, APP_TAGLINE, LOGO_FULL_SVG, LOGO_ICON_PNG, LOGO_ICON_SVG

    assert APP_NAME == "NexaFlow AI"
    assert APP_TAGLINE == "From Intent to Action."
    assert LOGO_ICON_PNG.exists()
    assert LOGO_ICON_SVG.exists()
    assert LOGO_FULL_SVG.exists()
