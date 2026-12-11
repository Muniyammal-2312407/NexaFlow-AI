"""Reusable Midnight Indigo & Electric Violet UI components for NexaFlow AI."""

from __future__ import annotations

import base64
import html
from pathlib import Path
from typing import Any, Callable

import pandas as pd
import plotly.io as pio
import streamlit as st

from config import APP_NAME, APP_TAGLINE, LOGO_ICON_PNG, LOGO_ICON_SVG, RuntimeConfig, THEME


def get_logo_data_uri(size_px: int = 36) -> str:
    """Return an HTML img tag or inline SVG data URI for the NexaFlow logo."""
    if LOGO_ICON_SVG.exists():
        raw = LOGO_ICON_SVG.read_bytes()
        b64 = base64.b64encode(raw).decode("ascii")
        return f"<img src='data:image/svg+xml;base64,{b64}' width='{size_px}' height='{size_px}' alt='NexaFlow AI logo' style='border-radius:10px;display:block;'/>"
    if LOGO_ICON_PNG.exists():
        raw = LOGO_ICON_PNG.read_bytes()
        b64 = base64.b64encode(raw).decode("ascii")
        return f"<img src='data:image/png;base64,{b64}' width='{size_px}' height='{size_px}' alt='NexaFlow AI logo' style='border-radius:10px;display:block;'/>"
    return "✦"


def apply_dark_plotly_theme(fig: Any) -> Any:
    """Style Plotly figure cleanly to match the Midnight Indigo dark surface."""
    fig.update_layout(
        paper_bgcolor=THEME["card"],
        plot_bgcolor=THEME["chat_surface"],
        font={"color": THEME["text"], "family": "Inter, Segoe UI, sans-serif"},
        title_font={"color": THEME["text"], "size": 16},
        xaxis={"gridcolor": THEME["border"], "zerolinecolor": THEME["border"]},
        yaxis={"gridcolor": THEME["border"], "zerolinecolor": THEME["border"]},
    )
    return fig


def render_mode_badge(runtime_cfg: RuntimeConfig) -> None:
    """Render honest execution mode indicator clearly distinguishing Gemini vs Local mode."""
    if runtime_cfg.active_mode == "Gemini AI Mode":
        st.markdown(
            f"<span class='nf-badge nf-badge-success'>● Gemini AI Mode ({html.escape(runtime_cfg.gemini_model)})</span>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            "<span class='nf-badge nf-badge-info'>● Local Deterministic Mode (Gemini API Not Configured)</span>",
            unsafe_allow_html=True,
        )


def render_app_header(title: str, subtitle: str, runtime_cfg: RuntimeConfig) -> None:
    """Render consistent branded page header with NexaFlow logo and status badge."""
    logo_html = get_logo_data_uri(size_px=38)
    badge_html = (
        f"<span class='nf-badge nf-badge-success'>● Gemini AI ({html.escape(runtime_cfg.gemini_model)})</span>"
        if runtime_cfg.active_mode == "Gemini AI Mode"
        else "<span class='nf-badge nf-badge-info'>● Local Deterministic Mode</span>"
    )
    st.markdown(
        f"""
        <div class='nf-app-header'>
          <div class='nf-app-header-left'>
            {logo_html}
            <div>
              <h1 class='nf-page-title'>{html.escape(title)}</h1>
              <div class='nf-meta'>{html.escape(subtitle)}</div>
            </div>
          </div>
          <div>{badge_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _collapse_to_seven_stages(raw_stages: list[dict[str, str]]) -> list[dict[str, str]]:
    """Map backend 8-stage activity list into the compact 7-stage display."""
    by_label = {s["label"]: s["status"] for s in raw_stages}
    exec_status = by_label.get("Executing tools", "Waiting")
    if by_label.get("Waiting for approval") == "Waiting for approval":
        exec_status = "Waiting for approval"

    return [
        {"label": "Understanding request", "status": by_label.get("Understanding request", "Waiting")},
        {"label": "Planning", "status": by_label.get("Planning task", "Waiting")},
        {"label": "Tool selection", "status": by_label.get("Selecting tools", "Waiting")},
        {"label": "Safety check", "status": by_label.get("Checking permissions", "Waiting")},
        {"label": "Execution", "status": exec_status},
        {"label": "Verification", "status": by_label.get("Verifying results", "Waiting")},
        {"label": "Final result", "status": by_label.get("Preparing final response", "Waiting")},
    ]


def render_compact_activity_panel(snapshot: dict[str, Any]) -> None:
    """Collapsible Agent Activity panel showing stage statuses, tool names, elapsed time, and step results."""
    status = snapshot.get("status", "IDLE")
    stages_7 = _collapse_to_seven_stages(snapshot.get("stages", []))
    task_short = str(snapshot.get("task_name", "Ready"))[:60]

    current_stage = "Ready"
    for item in stages_7:
        if item["status"] in {"Running", "Waiting for approval", "Failed"}:
            current_stage = f"{item['label']} ({item['status']})"
            break
        if item["status"] == "Completed":
            current_stage = f"{item['label']} (Completed)"

    status_icon = {
        "COMPLETED": "✅",
        "AWAITING_APPROVAL": "🛡️",
        "WAITING_FOR_APPROVAL": "🛡️",
        "RUNNING": "⚡",
        "QUEUED": "⏳",
        "FAILED": "❌",
        "REJECTED": "⛔",
    }.get(status, "●")

    expander_label = f"{status_icon} Agent Activity: {status} • {current_stage} — {task_short}"

    with st.expander(expander_label, expanded=False):
        if status in {"RUNNING", "QUEUED"}:
            st.markdown(
                f"<span class='nf-pulse-dot'></span><span style='color:{THEME['secondary_accent']};font-size:13px;font-weight:600;'>"
                f"Active tool: <code>{html.escape(str(snapshot.get('current_tool', '-')))}</code></span>",
                unsafe_allow_html=True,
            )

        stage_css = {
            "Completed": ("nf-st-completed", "✅"),
            "Running": ("nf-st-running", "⚡"),
            "Waiting for approval": ("nf-st-approval", "🛡️"),
            "Failed": ("nf-st-failed", "❌"),
            "Waiting": ("nf-st-waiting", "⏳"),
        }
        pills_html = []
        for st_item in stages_7:
            st_status = st_item["status"]
            css_cls, icon = stage_css.get(st_status, ("nf-st-waiting", "⏳"))
            pills_html.append(
                f"<div class='nf-stage-pill {css_cls}'>"
                f"{icon} {html.escape(st_item['label'])}<br>"
                f"<span style='font-size:11px;opacity:0.88;'>{html.escape(st_status)}</span>"
                f"</div>"
            )
        st.markdown(f"<div class='nf-stage-grid'>{''.join(pills_html)}</div>", unsafe_allow_html=True)

        completed = snapshot.get("completed_steps", [])
        pending = snapshot.get("pending_steps", [])
        st.caption(
            f"Active Tool: `{snapshot.get('current_tool', '-')}` • "
            f"Elapsed: {snapshot.get('duration_ms', 0)} ms • "
            f"{len(completed)} completed / {len(pending)} pending"
        )

        if completed or pending:
            step_rows = [
                {
                    "Step": s["step_number"],
                    "Tool": s["tool"],
                    "Status": s["status"],
                    "Elapsed (ms)": s.get("duration_ms", 0),
                    "Result": str(s.get("summary", ""))[:110],
                }
                for s in completed
            ] + [
                {
                    "Step": p["step_number"],
                    "Tool": p["tool"],
                    "Status": "PENDING",
                    "Elapsed (ms)": 0,
                    "Result": p["title"],
                }
                for p in pending
            ]
            st.dataframe(pd.DataFrame(step_rows), width="stretch", hide_index=True)

        if snapshot.get("error_details"):
            st.error(f"Error: {snapshot['error_details']}")


def render_approval_card(
    req: dict[str, Any],
    on_approve: Callable[[str], None],
    on_reject: Callable[[str], None],
    key_prefix: str = "chat",
) -> None:
    """Compact dark Approval Card inside conversation or Safety Center."""
    aid = req["approval_id"]
    action_type = req["action_type"]
    proposed = req["proposed_changes"]

    if action_type == "excel_workbook_update" and isinstance(proposed, dict):
        action_title = "Update Excel Workbook (Add Summary Sheet)"
        src_name = Path(proposed.get("source_file", "")).name or "-"
        dst_name = Path(proposed.get("target_output_file", "")).name or "-"
        changes_summary = (
            f"Preserve original sheets ({', '.join(proposed.get('preserved_worksheets', []))}) "
            "and write a new workbook copy with a formatted Summary worksheet."
        )
    else:
        action_title = "Organize Output Files"
        src_name = Path(req.get("target_path", "")).name or "outputs"
        dst_name = f"{src_name}/<Category>/"
        move_cnt = len(proposed) if isinstance(proposed, list) else 0
        changes_summary = f"Move {move_cnt} file(s) into extension category folders (no deletions)."

    st.markdown(
        f"""
        <div class='nf-card' style='border-left: 4px solid {THEME["warning"]};'>
          <div style='display:flex;justify-content:space-between;align-items:center;'>
            <strong>🛡️ Approval Required — {html.escape(action_title)}</strong>
            <span class='nf-badge nf-badge-warning'>{html.escape(req["decision"])}</span>
          </div>
          <div style='font-size:14px;color:{THEME["muted"]};margin:6px 0;'>
            {html.escape(changes_summary)}
          </div>
          <div style='font-size:13px;'>
            <strong>File:</strong> <code>{html.escape(src_name)}</code> → <code>{html.escape(dst_name)}</code>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if action_type == "excel_workbook_update" and isinstance(proposed, dict):
        preview_rows = proposed.get("summary_preview_rows", [])
        if preview_rows:
            with st.expander("Preview `Summary` Worksheet", expanded=False):
                preview_df = pd.DataFrame(preview_rows).fillna("").astype(str)
                st.dataframe(preview_df, width="stretch", hide_index=True)
    elif isinstance(proposed, list) and proposed:
        with st.expander(f"Preview File Moves ({len(proposed)})", expanded=False):
            st.dataframe(pd.DataFrame(proposed), width="stretch", hide_index=True)

    if req["decision"] == "PENDING":
        c1, c2 = st.columns(2)
        if c1.button("Approve", key=f"{key_prefix}_app_{aid}", type="primary", width="stretch"):
            on_approve(aid)
        if c2.button("Reject", key=f"{key_prefix}_rej_{aid}", width="stretch"):
            on_reject(aid)


def render_completion_card(meta: dict[str, Any], key_ns: str) -> None:
    """Compact dark Completion Card with verified metrics, files, charts, and downloads."""
    ver_status = meta.get("verification_status", "PASSED")
    artifacts = [a for a in meta.get("artifacts", []) if a.get("path") and Path(a["path"]).exists()]
    proof = meta.get("proof_of_value") or {}
    after = proof.get("after", {})
    before = proof.get("before", {})

    file_names = ", ".join(f"`{Path(a['path']).name}`" for a in artifacts) if artifacts else "None"
    exec_sec = after.get("actual_automation_seconds", 0)

    st.markdown(
        f"""
        <div class='nf-card' style='border-left: 4px solid {THEME["success"]};'>
          <div style='display:flex;justify-content:space-between;align-items:center;'>
            <strong><span class='nf-check-pop'>✅</span> Task Completed</strong>
            <span class='nf-badge nf-badge-success'>Verified: {html.escape(str(ver_status))} • {exec_sec}s</span>
          </div>
          <div style='font-size:13.5px;color:{THEME["muted"]};margin-top:6px;'>
            <strong>Tools:</strong> {html.escape(", ".join(meta.get("tools_selected", [])) or "-")} &nbsp;|&nbsp;
            <strong>Files Generated:</strong> {len(artifacts)}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if before and after:
        st.caption(
            f"Before: `{before.get('source_file', 'N/A')}` ({before.get('rows', 0)} rows, {before.get('missing_values_found', 0)} missing, "
            f"{before.get('duplicate_records_found', 0)} duplicates; est. manual ~{before.get('estimated_manual_minutes', 0)}m) • "
            f"After: completed in {exec_sec}s, files: {file_names}"
        )

    charts = meta.get("charts", [])
    if charts:
        with st.expander(f"📊 Charts ({len(charts)})", expanded=True):
            for idx, ch in enumerate(charts):
                fig = apply_dark_plotly_theme(pio.from_json(ch["plotly_json"]))
                st.plotly_chart(fig, width="stretch", key=f"{key_ns}_ch_{idx}")

    if artifacts:
        dl_cols = st.columns(len(artifacts))
        for idx, (col, art) in enumerate(zip(dl_cols, artifacts)):
            p = Path(art["path"])
            col.download_button(
                label=art.get("label", f"Download {p.name}"),
                data=p.read_bytes(),
                file_name=p.name,
                mime=art.get("mime", "application/octet-stream"),
                key=f"{key_ns}_dl_{idx}_{p.name}",
                width="stretch",
            )


def render_chat_message(
    msg: dict[str, Any],
    approval_mgr,
    on_approve: Callable[[str], None],
    on_reject: Callable[[str], None],
    on_retry: Callable[[str], None] | None = None,
) -> None:
    """Render NexaFlow AI user or assistant message bubble."""
    role = msg["role"]
    msg_id = msg["message_id"]
    ts = msg.get("created_at", "")
    attachments = msg.get("attachments", [])
    meta = msg.get("metadata", {})
    msg_type = msg.get("message_type", "text")

    if role == "user":
        chips = "".join(f"<span class='nf-file-chip'>📎 {html.escape(a)}</span> " for a in attachments)
        st.markdown(
            f"""
            <div class='nf-msg-row'>
              <div class='nf-msg-user'>
                <div class='nf-msg-meta' style='text-align:right;'>You • {html.escape(ts)}</div>
                <div>{html.escape(msg["content"]).replace(chr(10), "<br>")}</div>
                {f"<div>{chips}</div>" if chips else ""}
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    logo_sm = get_logo_data_uri(size_px=24)
    mode_tag = f" • {html.escape(str(meta.get('mode')))}" if meta.get("mode") else ""
    st.markdown(
        f"""
        <div class='nf-msg-row' style='margin-bottom:4px;'>
          <div class='nf-msg-assistant-head'>
            {logo_sm}
            <strong style='font-size:14px;color:{THEME["text"]};'>{html.escape(APP_NAME)}</strong>
            <span class='nf-msg-meta'>{html.escape(ts)}{mode_tag}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.container(border=True):
        if msg_type == "error":
            st.error(msg["content"])
            if on_retry is not None and st.button("Retry", key=f"retry_{msg_id}"):
                on_retry(msg_id)
        else:
            st.markdown(msg["content"])

        for warn in meta.get("security_warnings", []):
            st.warning(f"🔒 **Untrusted Document Content Ignored:** {warn}")

        if msg_type == "approval_request" and meta.get("approval_id"):
            req = approval_mgr.get_request(meta["approval_id"])
            if req:
                render_approval_card(req, on_approve=on_approve, on_reject=on_reject, key_prefix=f"msg_{msg_id}")

        if msg_type == "execution_result" and meta:
            render_completion_card(meta, key_ns=f"comp_{msg_id}")

        with st.expander("Copy response", expanded=False):
            st.code(msg["content"], language="markdown")
