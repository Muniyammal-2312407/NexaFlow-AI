"""Report Generator tool producing downloadable Markdown and HTML reports."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from config import ALLOWED_WORKSPACE_ROOTS, REPORTS_DIR
from safety.permissions import ensure_within_workspace
from utils.helpers import generate_id, to_json_safe, utc_now_iso


def _build_markdown_report(
    task_id: str,
    user_request: str,
    mode: str,
    tabular_data: dict[str, Any] | None,
    workbook_update_data: dict[str, Any] | None,
    text_data: dict[str, Any] | None,
    calc_data: dict[str, Any] | None,
    org_data: dict[str, Any] | None,
    verifier_data: dict[str, Any] | None,
    step_summaries: list[dict[str, Any]],
) -> str:
    lines = [
        "# TaskPilot AI – Execution Report",
        "",
        f"- **Task ID:** `{task_id}`",
        f"- **Generated At:** {utc_now_iso()}",
        f"- **Execution Mode:** {mode}",
        f"- **User Request:** {user_request}",
        "",
        "---",
        "",
    ]

    if tabular_data:
        metrics = tabular_data.get("sales_metrics", {})
        lines.extend(
            [
                "## 1. Dataset & Sales Analysis",
                "",
                f"- **File Analyzed:** `{tabular_data.get('file_name', 'N/A')}`",
                f"- **Shape:** {tabular_data.get('row_count', 0)} rows × {tabular_data.get('column_count', 0)} columns",
                f"- **Total Missing Values:** {tabular_data.get('total_missing_values', 0)} (across {tabular_data.get('rows_with_missing', 0)} rows)",
                f"- **Duplicate Rows:** {tabular_data.get('duplicate_count', 0)}",
            ]
        )
        if tabular_data.get("worksheet_names"):
            lines.append(
                f"- **Worksheets ({tabular_data.get('worksheet_count', 0)}):** {', '.join(tabular_data['worksheet_names'])} "
                f"(Primary: `{tabular_data.get('primary_worksheet', '')}`)"
            )
        if metrics:
            if "total_revenue" in metrics:
                lines.append(f"- **Total Revenue:** ${metrics['total_revenue']:,.2f}")
                lines.append(f"- **Average Sales:** ${metrics['average_sales']:,.2f}")
                lines.append(f"- **Median Sales:** ${metrics['median_sales']:,.2f}")
                lines.append(f"- **Min / Max Sale:** ${metrics['min_single_sale']:,.2f} / ${metrics['max_single_sale']:,.2f}")
            if "top_selling_product" in metrics:
                top = metrics["top_selling_product"]
                lines.append(
                    f"- **Top-Selling Product:** {top['product']} "
                    f"(${top['revenue']:,.2f} revenue, {top.get('transactions', 0)} transactions)"
                )

        missing_by_col = tabular_data.get("missing_by_column", {})
        if missing_by_col:
            lines.extend(["", "### Missing Values Breakdown", "", "| Column | Missing Count |", "| --- | ---: |"])
            for col, cnt in missing_by_col.items():
                lines.append(f"| {col} | {cnt} |")

        prod_breakdown = metrics.get("product_breakdown", [])
        if prod_breakdown:
            lines.extend(["", "### Product Performance", "", "| Product | Total Revenue | Units | Transactions |", "| --- | ---: | ---: | ---: |"])
            for row in prod_breakdown[:10]:
                prod_name = next((v for k, v in row.items() if "product" in k.lower() or "item" in k.lower()), "Item")
                rev = row.get("total_revenue", 0.0)
                units = row.get("total_units", "-")
                tx = row.get("transactions", 0)
                lines.append(f"| {prod_name} | ${float(rev):,.2f} | {units} | {tx} |")
        lines.append("")

    if workbook_update_data:
        lines.extend(
            [
                "## 2. Excel Workbook Automation",
                "",
                f"- **Original File Preserved:** `{workbook_update_data.get('source_file', 'N/A')}`",
                f"- **Updated Workbook Saved:** `{workbook_update_data.get('updated_workbook_path', 'N/A')}`",
                f"- **Preserved Original Worksheets:** {', '.join(workbook_update_data.get('preserved_worksheets', []))}",
                f"- **Added Worksheet:** `Summary` ({workbook_update_data.get('summary_rows_written', 0)} rows written)",
                "",
            ]
        )

    if text_data:
        lines.extend(
            [
                "## Document Summary",
                "",
                f"- **Source:** `{text_data.get('source', 'N/A')}`",
                f"- **Method:** {text_data.get('method', 'Extractive')}",
                f"- **Word Count:** {text_data.get('word_count', 0)}",
                "",
                f"**Summary:** {text_data.get('executive_summary', '')}",
                "",
                "### Key Points",
                "",
            ]
        )
        for pt in text_data.get("key_points", []):
            lines.append(f"- {pt}")
        lines.append("")

    if calc_data:
        lines.extend(
            [
                "## Mathematical Calculation",
                "",
                f"- **Expression:** `{calc_data.get('expression', '')}`",
                f"- **Result:** **{calc_data.get('result', '')}**",
                "",
            ]
        )

    if org_data:
        lines.extend(
            [
                "## Output File Organization",
                "",
                f"- **Target Directory:** `{org_data.get('directory', '')}`",
                f"- **Moved Files:** {org_data.get('moved_count', 0)}",
                "",
            ]
        )

    if verifier_data:
        lines.extend(
            [
                "## Artifact Verification",
                "",
                f"- **Checked:** {verifier_data.get('verified_count', 0)}/{verifier_data.get('total_checked', 0)} passed",
                "",
            ]
        )

    if step_summaries:
        lines.extend(
            [
                "## Execution Plan & Tool Timeline",
                "",
                "| Step | Title | Tool | Status | Duration (ms) | Output Summary |",
                "| :---: | --- | --- | --- | ---: | --- |",
            ]
        )
        for step in step_summaries:
            lines.append(
                f"| {step.get('step_number', '-')} | {step.get('title', '')} | "
                f"`{step.get('tool', '')}` | {step.get('status', '')} | "
                f"{step.get('duration_ms', 0)} | {step.get('summary', '')} |"
            )
        lines.append("")

    lines.append("*Generated autonomously by TaskPilot AI with verified tool outputs.*")
    return "\n".join(lines)


def _build_html_report(
    markdown_text: str,
    task_id: str,
    user_request: str,
    tabular_data: dict[str, Any] | None,
    charts: list[dict[str, Any]],
) -> str:
    metrics_cards = ""
    if tabular_data:
        m = tabular_data.get("sales_metrics", {})
        top = m.get("top_selling_product", {})
        cards = [
            ("Rows Analyzed", str(tabular_data.get("row_count", 0))),
            ("Total Revenue", f"${m.get('total_revenue', 0.0):,.2f}" if "total_revenue" in m else "N/A"),
            ("Missing / Duplicates", f"{tabular_data.get('total_missing_values', 0)} / {tabular_data.get('duplicate_count', 0)}"),
            ("Top Product", str(top.get("product", "N/A"))),
        ]
        card_html = "".join(
            f"<div class='kpi'><div class='kpi-label'>{html.escape(label)}</div>"
            f"<div class='kpi-val'>{html.escape(val)}</div></div>"
            for label, val in cards
        )
        metrics_cards = f"<div class='kpi-grid'>{card_html}</div>"

    chart_blocks = []
    chart_scripts = []
    for idx, chart in enumerate(charts):
        div_id = f"chart_{idx}"
        chart_blocks.append(
            f"<div class='card'><h3>{html.escape(chart.get('title', 'Chart'))}</h3>"
            f"<div id='{div_id}' style='height:380px;'></div></div>"
        )
        chart_scripts.append(
            f"Plotly.newPlot('{div_id}', {chart['plotly_json']}.data, {chart['plotly_json']}.layout, {{responsive: true}});"
        )

    plotly_head = (
        '<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>'
        if charts
        else ""
    )

    escaped_md = html.escape(markdown_text)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>TaskPilot AI Report - {html.escape(task_id)}</title>
{plotly_head}
<style>
  body {{ font-family: 'Segoe UI', system-ui, sans-serif; background: #F5F7FB; color: #202938; margin: 0; padding: 32px; }}
  .container {{ max-width: 1000px; margin: 0 auto; }}
  .header {{ background: #243B64; color: #FFFFFF; padding: 24px 28px; border-radius: 12px; margin-bottom: 20px; }}
  .header h1 {{ margin: 0 0 8px 0; font-size: 24px; }}
  .header p {{ margin: 0; opacity: 0.9; font-size: 14px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 20px; }}
  .kpi {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; padding: 16px; }}
  .kpi-label {{ font-size: 12px; color: #64748B; text-transform: uppercase; }}
  .kpi-val {{ font-size: 22px; font-weight: 700; color: #243B64; margin-top: 6px; }}
  .card {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px; padding: 20px; margin-bottom: 18px; }}
  pre {{ white-space: pre-wrap; font-family: Consolas, monospace; font-size: 13px; line-height: 1.5; background: #F8FAFC; padding: 16px; border-radius: 8px; border: 1px solid #E2E8F0; }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <h1>TaskPilot AI — Execution Report</h1>
    <p>Task ID: {html.escape(task_id)} | Request: {html.escape(user_request)}</p>
  </div>
  {metrics_cards}
  {"".join(chart_blocks)}
  <div class="card">
    <h3>Full Report Details</h3>
    <pre>{escaped_md}</pre>
  </div>
</div>
<script>
{"".join(chart_scripts)}
</script>
</body>
</html>
"""


def run_report_generator(
    task_id: str | None = None,
    user_request: str = "Automated Task Report",
    mode: str = "Local Deterministic Mode",
    context_data: dict[str, Any] | None = None,
    step_summaries: list[dict[str, Any]] | None = None,
    charts: list[dict[str, Any]] | None = None,
    output_dir: str | Path = REPORTS_DIR,
    allowed_roots: tuple[Path, ...] = ALLOWED_WORKSPACE_ROOTS,
    **_: Any,
) -> dict[str, Any]:
    """Generate downloadable Markdown and HTML reports inside workspace outputs."""
    resolved_dir = ensure_within_workspace(
        output_dir, allowed_roots=allowed_roots, allow_write=True
    )
    resolved_dir.mkdir(parents=True, exist_ok=True)

    tid = task_id or generate_id("rpt")
    ctx = context_data or {}
    tabular_data = ctx.get("excel_analyzer") or ctx.get("csv_analyzer")
    workbook_update_data = ctx.get("excel_updater")
    text_data = ctx.get("text_summarizer")
    calc_data = ctx.get("calculator")
    org_data = ctx.get("file_organizer")
    verifier_data = ctx.get("file_verifier")
    chart_list = charts or ctx.get("_charts", [])

    md_content = _build_markdown_report(
        task_id=tid,
        user_request=user_request,
        mode=mode,
        tabular_data=tabular_data,
        workbook_update_data=workbook_update_data,
        text_data=text_data,
        calc_data=calc_data,
        org_data=org_data,
        verifier_data=verifier_data,
        step_summaries=step_summaries or [],
    )
    html_content = _build_html_report(
        markdown_text=md_content,
        task_id=tid,
        user_request=user_request,
        tabular_data=tabular_data,
        charts=chart_list,
    )

    md_path = resolved_dir / f"report_{tid}.md"
    html_path = resolved_dir / f"report_{tid}.html"
    md_path.write_text(md_content, encoding="utf-8")
    html_path.write_text(html_content, encoding="utf-8")

    return {
        "status": "success",
        "tool": "report_generator",
        "summary": f"Generated downloadable Markdown (`{md_path.name}`) and HTML (`{html_path.name}`) reports.",
        "data": to_json_safe(
            {
                "markdown_path": str(md_path),
                "html_path": str(html_path),
                "markdown_content": md_content,
            }
        ),
        "charts": [],
        "artifacts": [
            {"label": "Download Markdown Report (.md)", "path": str(md_path), "mime": "text/markdown"},
            {"label": "Download HTML Report (.html)", "path": str(html_path), "mime": "text/html"},
        ],
    }
