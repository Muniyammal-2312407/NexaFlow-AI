"""Reusable UI components for Chat workspace, Live Activity, Approvals, and Completion Cards."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Callable

import pandas as pd
import plotly.io as pio
import streamlit as st

from config import RuntimeConfig, THEME


def render_mode_badge(runtime_cfg: RuntimeConfig) -> None:
    """Render honest execution mode indicator clearly distinguishing Gemini vs Local mode."""
    if runtime_cfg.active_mode == "Gemini AI Mode":
        st.markdown(
            f"<span class='tp-badge tp-badge-success'>● Gemini AI Mode ({html.escape(runtime_cfg.gemini_model)})</span> "
            "<span style='color:#667085;font-size:13px;'>LLM NLU & Planning + Real Local Tool Execution</span>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            "<span class='tp-badge tp-badge-info'>● Local Deterministic Mode (No API Key)</span> "
            "<span style='color:#667085;font-size:13px;'>Deterministic Planner + Real Pandas/OpenPyXL/Plotly Execution (LLM not active)</span>",
            unsafe_allow_html=True,
        )


def render_live_activity_panel(snapshot: dict[str, Any]) -> None:
    """Render the 8-stage Live Agent Activity panel with real backend execution status."""
    status = snapshot.get("status", "IDLE")
    badge_cls = {
        "COMPLETED": "tp-badge-success",
        "AWAITING_APPROVAL": "tp-badge-warning",
        "WAITING_FOR_APPROVAL": "tp-badge-warning",
        "RUNNING": "tp-badge-info",
        "QUEUED": "tp-badge-info",
        "FAILED": "tp-badge-danger",
        "REJECTED": "tp-badge-warning",
    }.get(status, "tp-badge-info")

    st.markdown(
        f"""
        <div class='tp-activity-panel'>
          <div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;'>
            <strong style='font-size:15px;color:{THEME["text"]};'>⚡ Live Agent Activity</strong>
            <span class='tp-badge {badge_cls}'>{html.escape(str(status))}</span>
          </div>
          <div style='font-size:12px;color:{THEME["muted"]};margin-bottom:10px;'>
            <strong>Task:</strong> {html.escape(str(snapshot.get("task_name", "Idle"))[:90])}<br>
            <strong>Active Tool:</strong> <code>{html.escape(str(snapshot.get("current_tool", "-")))}</code> &nbsp;|&nbsp;
            <strong>Duration:</strong> {snapshot.get("duration_ms", 0)} ms
          </div>
        """,
        unsafe_allow_html=True,
    )

    stage_css = {
        "Completed": ("tp-st-completed", "✅"),
        "Running": ("tp-st-running", "⚡"),
        "Waiting for approval": ("tp-st-approval", "🛡️"),
        "Failed": ("tp-st-failed", "❌"),
        "Waiting": ("tp-st-waiting", "⏳"),
    }
    rows_html = []
    for st_item in snapshot.get("stages", []):
        st_status = st_item["status"]
        css_cls, icon = stage_css.get(st_status, ("tp-st-waiting", "⏳"))
        rows_html.append(
            f"<div class='tp-stage-row {css_cls}'>"
            f"<span>{icon} {html.escape(st_item['label'])}</span>"
            f"<span style='font-size:11px;font-weight:600;'>{html.escape(st_status)}</span>"
            f"</div>"
        )
    st.markdown("".join(rows_html) + "</div>", unsafe_allow_html=True)

    completed = snapshot.get("completed_steps", [])
    pending = snapshot.get("pending_steps", [])
    if completed or pending:
        with st.expander(f"Step Progress ({len(completed)} done / {len(pending)} pending)", expanded=False):
            for s in completed:
                st.markdown(f"✅ **Step {s['step_number']}** (`{s['tool']}`) — {s.get('duration_ms', 0)} ms")
            for p in pending:
                st.markdown(f"⏳ **Step {p['step_number']}** (`{p['tool']}`) — {p['title']}")
    if snapshot.get("error_details"):
        st.error(f"Error: {snapshot['error_details']}")


def render_approval_card(
    req: dict[str, Any],
    on_approve: Callable[[str], None],
    on_reject: Callable[[str], None],
    key_prefix: str = "chat",
) -> None:
    """Render an inline Human Approval card inside conversation or Safety Center."""
    aid = req["approval_id"]
    action_type = req["action_type"]
    proposed = req["proposed_changes"]

    if action_type == "excel_workbook_update" and isinstance(proposed, dict):
        action_title = "Update Excel Workbook (Add Summary Worksheet)"
        desc = "Creates a new workbook copy preserving all original sheets and adding a formatted Summary tab."
        src_name = Path(proposed.get("source_file", "")).name or "-"
        dst_name = Path(proposed.get("target_output_file", "")).name or "-"
    else:
        action_title = "Organize Output Files by Extension"
        desc = "Moves generated deliverables into category subfolders inside the workspace. Never deletes files."
        src_name = Path(req.get("target_path", "")).name or "outputs"
        dst_name = f"{src_name}/<Category>/"

    st.markdown(
        f"""
        <div class='tp-card' style='border-left: 4px solid {THEME["warning"]};'>
          <div style='display:flex;justify-content:space-between;align-items:center;'>
            <strong>🛡️ Human Approval Required — {html.escape(action_title)}</strong>
            <span class='tp-badge tp-badge-warning'>{html.escape(req["decision"])}</span>
          </div>
          <p style='margin:6px 0 8px 0;color:{THEME["muted"]};font-size:13px;'>{html.escape(desc)}</p>
          <div style='font-size:12px;'>
            <strong>Approval ID:</strong> <code>{html.escape(aid)}</code> &nbsp;|&nbsp;
            <strong>Source:</strong> <code>{html.escape(src_name)}</code> &nbsp;→&nbsp;
            <strong>Destination:</strong> <code>{html.escape(dst_name)}</code>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if action_type == "excel_workbook_update" and isinstance(proposed, dict):
        preview_rows = proposed.get("summary_preview_rows", [])
        if preview_rows:
            with st.expander("Preview Proposed `Summary` Worksheet & Preserved Sheets", expanded=True):
                st.caption(f"Preserved original worksheets: {', '.join(proposed.get('preserved_worksheets', []))}")
                preview_df = pd.DataFrame(preview_rows).fillna("").astype(str)
                st.dataframe(preview_df, width="stretch", hide_index=True)
    elif isinstance(proposed, list) and proposed:
        with st.expander(f"Preview Proposed File Moves ({len(proposed)} file(s))", expanded=True):
            st.dataframe(pd.DataFrame(proposed), width="stretch", hide_index=True)

    if req["decision"] == "PENDING":
        c1, c2 = st.columns(2)
        if c1.button("✅ Approve & Execute", key=f"{key_prefix}_app_{aid}", type="primary", width="stretch"):
            on_approve(aid)
        if c2.button("⛔ Reject Operation", key=f"{key_prefix}_rej_{aid}", width="stretch"):
            on_reject(aid)


def render_completion_card(meta: dict[str, Any], key_ns: str) -> None:
    """Render polished Completion Card with actual metrics, verification, charts, and downloads."""
    status = meta.get("status", "COMPLETED")
    ver_status = meta.get("verification_status", "PASSED")
    tools = ", ".join(f"`{t}`" for t in meta.get("tools_selected", []))
    artifacts = [a for a in meta.get("artifacts", []) if a.get("path") and Path(a["path"]).exists()]
    proof = meta.get("proof_of_value") or {}
    after = proof.get("after", {})
    before = proof.get("before", {})

    st.markdown(
        f"""
        <div class='tp-card' style='border-left: 4px solid {THEME["success"]};'>
          <div style='display:flex;justify-content:space-between;align-items:center;'>
            <strong>✅ Autopilot Execution Completed</strong>
            <span class='tp-badge tp-badge-success'>Verification: {html.escape(str(ver_status))}</span>
          </div>
          <div style='font-size:13px;margin-top:8px;'>
            <strong>Task ID:</strong> <code>{html.escape(str(meta.get("task_id", "-")))}</code> &nbsp;|&nbsp;
            <strong>Status:</strong> {html.escape(str(status))} &nbsp;|&nbsp;
            <strong>Actual Execution:</strong> {after.get("actual_automation_seconds", 0)}s
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if tools:
        st.caption(f"Tools executed: {tools}")

    if before and after:
        b_col, a_col = st.columns(2)
        b_col.info(
            f"**Before Automation:** `{before.get('source_file', 'N/A')}` • "
            f"{before.get('rows', 0)} rows ({before.get('worksheets', 0)} sheet(s)) • "
            f"{before.get('missing_values_found', 0)} missing / {before.get('duplicate_records_found', 0)} dup(s) • "
            f"Est. Manual Effort: ~{before.get('estimated_manual_minutes', 0)} min *(estimate)*"
        )
        a_col.success(
            f"**After Automation (Actual):** Executed in **{after.get('actual_automation_seconds', 0)}s** • "
            f"Summary Sheet Added: **{'Yes' if after.get('summary_sheet_added') else 'No'}** • "
            f"Artifacts Generated: **{len(artifacts)}** • Verified: **{after.get('files_verified', len(artifacts))}**"
        )

    charts = meta.get("charts", [])
    if charts:
        with st.expander(f"📊 Interactive Analytics Charts ({len(charts)})", expanded=True):
            for idx, ch in enumerate(charts):
                fig = pio.from_json(ch["plotly_json"])
                st.plotly_chart(fig, width="stretch", key=f"{key_ns}_ch_{idx}")

    if artifacts:
        st.markdown("**Download Generated Files:**")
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
    """Render a ChatGPT-style user or assistant message bubble."""
    role = msg["role"]
    msg_id = msg["message_id"]
    ts = msg.get("created_at", "")
    attachments = msg.get("attachments", [])
    meta = msg.get("metadata", {})
    msg_type = msg.get("message_type", "text")

    if role == "user":
        chips = "".join(f"<span class='tp-file-chip'>📎 {html.escape(a)}</span> " for a in attachments)
        st.markdown(
            f"""
            <div class='tp-msg-row'>
              <div class='tp-msg-user'>
                <div class='tp-msg-meta'><strong>You</strong> • {html.escape(ts)}</div>
                <div>{html.escape(msg["content"]).replace(chr(10), "<br>")}</div>
                {f"<div>{chips}</div>" if chips else ""}
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # Assistant message bubble
    st.markdown(
        f"""
        <div class='tp-msg-row'>
          <div class='tp-msg-assistant'>
            <div class='tp-msg-meta'>
              <strong>🧭 TaskPilot AI</strong> • {html.escape(ts)}
              {f"• <span style='color:{THEME['primary']};font-weight:600;'>{html.escape(str(meta.get('mode')))}</span>" if meta.get("mode") else ""}
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.container(border=False):
        if msg_type == "error":
            st.error(msg["content"])
            if on_retry is not None:
                if st.button("🔄 Retry Task", key=f"retry_{msg_id}"):
                    on_retry(msg_id)
        else:
            st.markdown(msg["content"])

        for warn in meta.get("security_warnings", []):
            st.warning(f"🔒 **Untrusted Document Instruction Blocked:** {warn}")

        if msg_type == "approval_request" and meta.get("approval_id"):
            req = approval_mgr.get_request(meta["approval_id"])
            if req:
                render_approval_card(req, on_approve=on_approve, on_reject=on_reject, key_prefix=f"msg_{msg_id}")

        if msg_type == "execution_result" and meta:
            render_completion_card(meta, key_ns=f"comp_{msg_id}")

        with st.expander("📋 Copy Response", expanded=False):
            st.code(msg["content"], language="markdown")
