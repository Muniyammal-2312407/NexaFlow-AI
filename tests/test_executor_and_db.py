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
