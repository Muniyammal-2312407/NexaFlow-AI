"""Structured Tool Registry with input schemas, permissions, and safe handlers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from tools.calculator import run_calculator
from tools.csv_analyzer import run_csv_analyzer
from tools.excel_analyzer import run_excel_analyzer
from tools.excel_updater import run_excel_updater
from tools.file_organizer import run_file_organizer
from tools.file_verifier import run_file_verifier
from tools.report_generator import run_report_generator
from tools.text_summarizer import run_text_summarizer


@dataclass(frozen=True)
class ToolSpec:
    """Metadata, schema, permissions, and callable entry point for a registered tool."""

    name: str
    display_name: str
    description: str
    is_mutating: bool
    requires_approval: bool
    parameters: dict[str, str]
    handler: Callable[..., dict[str, Any]]
    input_schema: dict[str, Any] = field(default_factory=dict)
    output_schema: dict[str, str] = field(default_factory=dict)
    permissions: tuple[str, ...] = ("workspace_read",)


class ToolRegistry:
    """Central structured registry of approved tools (no eval or arbitrary shell)."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        defaults = [
            ToolSpec(
                name="csv_analyzer",
                display_name="CSV Analyzer",
                description="Reads CSV datasets, computes stats, missing values, duplicates, revenue/product metrics, and Plotly charts.",
                is_mutating=False,
                requires_approval=False,
                parameters={"file_path": "Workspace path to a .csv file"},
                input_schema={"type": "object", "properties": {"file_path": {"type": "string"}}, "required": ["file_path"]},
                output_schema={"status": "str", "summary": "str", "data": "dict", "charts": "list"},
                permissions=("workspace_read", "read_only"),
                handler=run_csv_analyzer,
            ),
            ToolSpec(
                name="excel_analyzer",
                display_name="Excel Analyzer",
                description="Reads multi-sheet .xlsx workbooks via openpyxl/Pandas, profiles all sheets, detects missing/duplicate rows, computes totals/averages/min/max/top product, and builds charts.",
                is_mutating=False,
                requires_approval=False,
                parameters={"file_path": "Workspace path to an .xlsx workbook", "sheet_name": "Optional worksheet name"},
                input_schema={"type": "object", "properties": {"file_path": {"type": "string"}, "sheet_name": {"type": "string"}}, "required": ["file_path"]},
                output_schema={"status": "str", "summary": "str", "data": "dict", "charts": "list"},
                permissions=("workspace_read", "read_only"),
                handler=run_excel_analyzer,
            ),
            ToolSpec(
                name="excel_updater",
                display_name="Excel Workbook Updater",
                description="Previews and creates a new updated .xlsx workbook preserving original worksheets and adding a formatted Summary sheet (requires human approval).",
                is_mutating=True,
                requires_approval=True,
                parameters={"file_path": "Source .xlsx or .csv file", "dry_run": "Preview first (bool)", "output_dir": "Output workspace directory"},
                input_schema={"type": "object", "properties": {"file_path": {"type": "string"}, "dry_run": {"type": "boolean"}, "output_dir": {"type": "string"}}, "required": ["file_path"]},
                output_schema={"status": "str", "summary": "str", "data": "dict", "artifacts": "list"},
                permissions=("workspace_write_copy", "requires_human_approval", "no_overwrite_original"),
                handler=run_excel_updater,
            ),
            ToolSpec(
                name="text_summarizer",
                display_name="Text Summarizer",
                description="Reads .txt/.md files or inline text and extracts key points, keywords, and concise summaries.",
                is_mutating=False,
                requires_approval=False,
                parameters={"file_path": "Workspace path to .txt/.md file", "text": "Optional inline text"},
                input_schema={"type": "object", "properties": {"file_path": {"type": "string"}, "text": {"type": "string"}}},
                output_schema={"status": "str", "summary": "str", "data": "dict"},
                permissions=("workspace_read", "read_only"),
                handler=run_text_summarizer,
            ),
            ToolSpec(
                name="file_organizer",
                display_name="File Organizer",
                description="Categorizes files by extension, previews move plan, and moves files only after explicit human approval.",
                is_mutating=True,
                requires_approval=True,
                parameters={"directory_path": "Workspace directory to organize", "dry_run": "Preview first (bool)"},
                input_schema={"type": "object", "properties": {"directory_path": {"type": "string"}, "dry_run": {"type": "boolean"}}},
                output_schema={"status": "str", "summary": "str", "data": "dict"},
                permissions=("workspace_move", "requires_human_approval", "no_delete"),
                handler=run_file_organizer,
            ),
            ToolSpec(
                name="report_generator",
                display_name="Report Generator",
                description="Generates downloadable Markdown and HTML reports combining execution findings, workbook updates, and charts.",
                is_mutating=True,
                requires_approval=False,
                parameters={"task_id": "Task identifier", "user_request": "Original request", "output_dir": "Output directory"},
                input_schema={"type": "object", "properties": {"task_id": {"type": "string"}, "user_request": {"type": "string"}, "output_dir": {"type": "string"}}},
                output_schema={"status": "str", "summary": "str", "data": "dict", "artifacts": "list"},
                permissions=("workspace_write_outputs",),
                handler=run_report_generator,
            ),
            ToolSpec(
                name="calculator",
                display_name="Safe Calculator",
                description="Performs validated AST-based mathematical calculations without eval/exec.",
                is_mutating=False,
                requires_approval=False,
                parameters={"expression": "Mathematical expression string"},
                input_schema={"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]},
                output_schema={"status": "str", "summary": "str", "data": "dict"},
                permissions=("compute_only",),
                handler=run_calculator,
            ),
            ToolSpec(
                name="file_verifier",
                display_name="File Verification Tool",
                description="Verifies saved .xlsx, .md, .html, and organized files on disk (existence, size, SHA-256 hash, openpyxl sheet integrity).",
                is_mutating=False,
                requires_approval=False,
                parameters={"file_paths": "List of workspace file paths to verify", "require_summary_sheet": "Verify Summary sheet in .xlsx"},
                input_schema={"type": "object", "properties": {"file_paths": {"type": "array"}, "require_summary_sheet": {"type": "boolean"}}},
                output_schema={"status": "str", "summary": "str", "data": "dict"},
                permissions=("workspace_read", "read_only"),
                handler=run_file_verifier,
            ),
        ]
        for spec in defaults:
            self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec:
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' is not in the approved ToolRegistry.")
        return self._tools[name]

    def has(self, name: str) -> bool:
        return name in self._tools

    def list_tools(self) -> list[ToolSpec]:
        return list(self._tools.values())

    def describe_for_planner(self) -> str:
        return "\n".join(
            f"- {t.name}: {t.description} (mutating={t.is_mutating}, requires_approval={t.requires_approval}, permissions={','.join(t.permissions)})"
            for t in self._tools.values()
        )
