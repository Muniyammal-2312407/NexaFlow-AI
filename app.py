"""TaskPilot AI — Track 1 Autopilot Autonomous Agent (Streamlit SaaS Frontend)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.io as pio
import streamlit as st

from agent.executor import AgentExecutor, ExecutionResult
from agent.job_manager import BackgroundJobManager
from config import (
    AGENT_STAGES,
    ALLOWED_READ_EXTENSIONS,
    DEFAULT_USER_ID,
    DEMO_ORGANIZE_DIR,
    SAMPLE_DATA_DIR,
    THEME,
    UPLOADS_DIR,
    get_runtime_config,
)
from database.history import HistoryRepository
from database.memory_store import PersistentMemoryStore
from safety.approval import ApprovalManager
from safety.permissions import SafetyViolationError, ensure_within_workspace
from safety.validator import ValidationError, validate_file_upload
from tools.csv_analyzer import run_csv_analyzer
from tools.excel_analyzer import run_excel_analyzer
from tools.file_organizer import run_file_organizer
from tools.registry import ToolRegistry
from tools.text_summarizer import run_text_summarizer
from utils.helpers import ensure_demo_organize_workspace, ensure_sample_sales_workbook

# Seed safe demo workspace and multi-sheet sample Excel workbook on startup
ensure_demo_organize_workspace(reset=False)
ensure_sample_sales_workbook(force=False)

st.set_page_config(
    page_title="TaskPilot AI — Track 1 Autopilot Agent",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom Modern AI SaaS Styling
st.markdown(
    f"""
    <style>
      .stApp {{
          background-color: {THEME['background']};
          color: {THEME['text']};
      }}
      section[data-testid="stSidebar"] {{
          background-color: {THEME['primary']};
          color: #FFFFFF;
      }}
      section[data-testid="stSidebar"] * {{
          color: #F8FAFC;
      }}
      section[data-testid="stSidebar"] .stRadio label {{
          padding: 6px 10px;
          border-radius: 8px;
      }}
      .tp-card {{
          background: {THEME['card']};
          border: 1px solid {THEME['border']};
          border-radius: 12px;
          padding: 18px 20px;
          margin-bottom: 14px;
          box-shadow: 0 1px 3px rgba(16, 24, 40, 0.04);
      }}
      .tp-kpi-label {{
          font-size: 12px;
          font-weight: 600;
          color: {THEME['muted']};
          text-transform: uppercase;
          letter-spacing: 0.04em;
      }}
      .tp-kpi-value {{
          font-size: 26px;
          font-weight: 700;
          color: {THEME['primary']};
          margin-top: 4px;
      }}
      .tp-badge {{
          display: inline-block;
          padding: 4px 10px;
          border-radius: 999px;
          font-size: 12px;
          font-weight: 600;
      }}
      .tp-badge-success {{ background: #DCFCE7; color: #166534; }}
      .tp-badge-warning {{ background: #FEF3C7; color: #92400E; }}
      .tp-badge-info {{ background: #DBEAFE; color: #1E40AF; }}
      .tp-badge-danger {{ background: #FEE2E2; color: #991B1B; }}
      .stage-pill {{
          border-radius: 10px;
          padding: 10px 8px;
          text-align: center;
          font-size: 12px;
          font-weight: 600;
          border: 1px solid {THEME['border']};
          background: #FFFFFF;
      }}
      .stage-completed {{ border-color: {THEME['success']}; background: #ECFDF5; color: #065F46; }}
      .stage-in_progress {{ border-color: {THEME['accent']}; background: #EFF6FF; color: #1E40AF; }}
      .stage-awaiting_approval {{ border-color: {THEME['warning']}; background: #FFFBEB; color: #92400E; }}
      .stage-failed {{ border-color: {THEME['danger']}; background: #FEF2F2; color: #991B1B; }}
      .stage-pending {{ border-color: {THEME['border']}; background: #F8FAFC; color: {THEME['muted']}; }}
    </style>
    """,
    unsafe_allow_html=True,
)


def init_session_state() -> None:
    if "provider_override" not in st.session_state:
        st.session_state.provider_override = "auto"
    if "max_retries" not in st.session_state:
        st.session_state.max_retries = 2
    if "user_id" not in st.session_state:
        st.session_state.user_id = DEFAULT_USER_ID
    if "last_execution" not in st.session_state:
        st.session_state.last_execution = None
    if "active_job_id" not in st.session_state:
        st.session_state.active_job_id = None
    if "recovered_on_boot" not in st.session_state:
        st.session_state.recovered_on_boot = False
    if "agent_prompt_input" not in st.session_state:
        st.session_state.agent_prompt_input = (
            "Analyze this sales Excel sheet, calculate total revenue, identify the best-selling product, "
            "find missing and duplicate records, update the workbook with a summary sheet, "
            "generate a report and organize the output files."
        )


init_session_state()

executor = AgentExecutor(max_retries=st.session_state.max_retries)
job_manager = BackgroundJobManager()
history_repo = HistoryRepository()
approval_mgr = ApprovalManager()
memory_store = PersistentMemoryStore()
registry = ToolRegistry()

# Recover any interrupted QUEUED/RUNNING jobs once on session boot (never auto-approves gated jobs)
if not st.session_state.recovered_on_boot:
    job_manager.recover_interrupted_jobs(run_async=True)
    st.session_state.recovered_on_boot = True

runtime_cfg = get_runtime_config(
    preferred_provider=st.session_state.provider_override,
    max_retries=st.session_state.max_retries,
)


def render_mode_banner() -> None:
    if runtime_cfg.active_mode == "Gemini AI Mode":
        st.markdown(
            f"<span class='tp-badge tp-badge-success'>● Gemini AI Mode ({runtime_cfg.gemini_model})</span> "
            "<span style='color:#64748B;font-size:13px;'>Track 1 Autopilot • LLM Planning + Real Local Tool Execution</span>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            "<span class='tp-badge tp-badge-info'>● Local Deterministic Mode (No API Key Required)</span> "
            "<span style='color:#64748B;font-size:13px;'>Track 1 Autopilot • Rule-Based Planner + Real Pandas/OpenPyXL/Plotly Execution</span>",
            unsafe_allow_html=True,
        )


def save_uploaded_file_safely(uploaded_file) -> Path:
    data = uploaded_file.getvalue()
    safe_name = validate_file_upload(
        filename=uploaded_file.name,
        size_bytes=len(data),
        allowed_extensions=ALLOWED_READ_EXTENSIONS,
    )
    dest = ensure_within_workspace(UPLOADS_DIR / safe_name, allow_write=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def render_stage_pipeline(stage_states: dict[str, str]) -> None:
    cols = st.columns(len(AGENT_STAGES))
    icons = {
        "completed": "✅",
        "in_progress": "⚡",
        "awaiting_approval": "🛡️",
        "failed": "❌",
        "pending": "⏳",
    }
    for col, stage in zip(cols, AGENT_STAGES):
        state = stage_states.get(stage, "pending")
        icon = icons.get(state, "⏳")
        col.markdown(
            f"<div class='stage-pill stage-{state}'>{icon}<br>{stage}</div>",
            unsafe_allow_html=True,
        )


def render_approval_box(req: dict, key_prefix: str) -> None:
    """Render detailed preview and Approve/Reject controls for a pending approval request."""
    action_type = req["action_type"]
    st.warning(
        f"🛡️ **Human Approval Required (`{req['approval_id']}`)** — "
        f"Action: `{action_type}` | Target: `{req['target_path']}`"
    )
    proposed = req["proposed_changes"]

    if action_type == "excel_workbook_update" and isinstance(proposed, dict):
        st.markdown(
            f"- **Original Source (Preserved Untouched):** `{proposed.get('source_file', '')}`\n"
            f"- **New Workbook Output:** `{proposed.get('target_output_file', '')}`\n"
            f"- **Original Worksheets Preserved:** {', '.join(proposed.get('preserved_worksheets', []))}\n"
            f"- **New Worksheet Added:** `{proposed.get('new_worksheet', 'Summary')}`"
        )
        preview_rows = proposed.get("summary_preview_rows", [])
        if preview_rows:
            st.caption("Preview of `Summary` Worksheet Rows:")
            st.dataframe(pd.DataFrame(preview_rows), width="stretch", hide_index=True)
    elif isinstance(proposed, list) and proposed:
        st.caption("Proposed File Organization Moves (No files deleted):")
        st.dataframe(pd.DataFrame(proposed), width="stretch", hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        if st.button("✅ Approve & Execute", key=f"{key_prefix}_app_{req['approval_id']}", type="primary"):
            outcome = executor.resolve_approval(
                req["approval_id"], approved=True, reason="Approved by user in UI"
            )
            st.success(outcome["summary"])
            if outcome.get("resumed_result") is not None:
                st.session_state.last_execution = outcome["resumed_result"]
            st.rerun()
    with c2:
        if st.button("⛔ Reject Changes", key=f"{key_prefix}_rej_{req['approval_id']}"):
            outcome = executor.resolve_approval(
                req["approval_id"], approved=False, reason="Rejected by user in UI"
            )
            st.info(outcome["summary"])
            if st.session_state.active_job_id:
                job = job_manager.get_job(st.session_state.active_job_id)
                if job:
                    st.session_state.last_execution = executor._build_result_from_job(job)
            st.rerun()


def render_proof_of_value(proof: dict) -> None:
    if not proof or not proof.get("before"):
        return
    before = proof["before"]
    after = proof["after"]
    st.markdown("### Proof of Real-World Value (Before vs. After Automation)")
    b_col, d_col, a_col = st.columns(3)
    with b_col:
        st.markdown(
            f"""
            <div class='tp-card' style='border-top: 4px solid #E6A23C;'>
              <strong>Before Automation</strong><br>
              <span style='font-size:13px;color:#64748B;'>Source: <code>{before.get('source_file', 'N/A')}</code></span><br>
              • Rows / Worksheets: <b>{before.get('rows', 0)}</b> / <b>{before.get('worksheets', 0)}</b><br>
              • Missing Values Found: <b>{before.get('missing_values_found', 0)}</b><br>
              • Duplicate Records Found: <b>{before.get('duplicate_records_found', 0)}</b><br>
              • Est. Manual Time*: <b>~{before.get('estimated_manual_minutes', 0)} min</b>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with d_col:
        st.markdown(
            """
            <div class='tp-card' style='border-top: 4px solid #5B8DEF;'>
              <strong>During Automation</strong><br>
              • Structured Multi-Step Plan<br>
              • Validated Tool Registry Execution<br>
              • Human-in-the-Loop Approval Gate<br>
              • SQLite Checkpoints & Audit Logs
            </div>
            """,
            unsafe_allow_html=True,
        )
    with a_col:
        wb_name = Path(after["updated_workbook"]).name if after.get("updated_workbook") else "N/A"
        st.markdown(
            f"""
            <div class='tp-card' style='border-top: 4px solid #16A36A;'>
              <strong>After Automation</strong><br>
              • Actual Execution Time: <b>{after.get('actual_automation_seconds', 0)}s</b><br>
              • Updated Workbook: <code>{wb_name}</code><br>
              • Summary Sheet Added: <b>{'Yes' if after.get('summary_sheet_added') else 'No'}</b><br>
              • Artifacts / Verified: <b>{after.get('artifacts_generated', 0)}</b> / <b>{after.get('files_verified', 0)}</b>
            </div>
            """,
            unsafe_allow_html=True,
        )
    st.caption(f"*{before.get('estimate_disclaimer', 'Manual time is an estimate.')}")


def render_execution_result(res: ExecutionResult) -> None:
    st.markdown("### 8-Stage Agent Workflow")
    render_stage_pipeline(res.stage_states)
    st.write("")

    status_badge_cls = {
        "COMPLETED": "tp-badge-success",
        "AWAITING_APPROVAL": "tp-badge-warning",
        "FAILED": "tp-badge-danger",
        "REJECTED": "tp-badge-warning",
    }.get(res.status, "tp-badge-info")

    st.markdown(
        f"""
        <div class='tp-card'>
          <div style='display:flex;justify-content:space-between;align-items:center;'>
            <div>
              <strong>Task ID:</strong> <code>{res.task_id}</code> &nbsp;|&nbsp;
              <strong>Job ID:</strong> <code>{res.job_id or '-'}</code> &nbsp;|&nbsp;
              <strong>Mode:</strong> {res.mode}
            </div>
            <span class='tp-badge {status_badge_cls}'>{res.status}</span>
          </div>
          <p style='margin:10px 0 0 0;'><strong>Understood Intent:</strong> {res.plan.understood_intent}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if res.duplicate_prevented:
        st.info("Duplicate execution prevented: returning existing tracked job/result for this idempotency key.")

    if res.plan.fallback_reason:
        st.info(res.plan.fallback_reason)

    if res.memory.security_warnings:
        for warn in res.memory.security_warnings:
            st.warning(f"🔒 **Untrusted Document Instruction Blocked:** {warn}")

    # Inline Human Approval Gate
    if res.status == "AWAITING_APPROVAL" and res.pending_approval_id:
        req = approval_mgr.get_request(res.pending_approval_id)
        if req and req["decision"] == "PENDING":
            render_approval_box(req, key_prefix="inline")
        elif req:
            st.info(f"Approval `{res.pending_approval_id}` status: **{req['decision']}**")

    # Execution Plan & Step Timeline
    with st.expander("🧭 Execution Plan & Tool Selection", expanded=False):
        st.dataframe(pd.DataFrame(res.plan.to_dict_list()), width="stretch", hide_index=True)

    st.markdown("### Execution Step Timeline")
    for step in res.memory.step_results:
        icon = "✅" if step["status"] == "COMPLETED" else ("🛡️" if step["status"] == "AWAITING_APPROVAL" else "❌")
        with st.expander(
            f"{icon} Step {step['step_number']}: {step['title']} — `{step['tool']}` ({step['status']} • {step['duration_ms']}ms • {step['attempts']} attempt(s))",
            expanded=True,
        ):
            st.markdown(step["summary"])

    with st.expander(f"🔎 Verification Report — Status: {res.verification.status}", expanded=False):
        st.write(res.verification.summary)
        for chk in res.verification.checks:
            c_icon = "✅" if chk["passed"] else "❌"
            st.write(f"{c_icon} **{chk['check']}** — {chk['detail']}")

    st.markdown("### Final Result & Outputs")
    st.markdown(res.final_response)

    tabular_data = res.memory.tool_outputs.get("excel_analyzer") or res.memory.tool_outputs.get("csv_analyzer")
    if tabular_data:
        metrics = tabular_data.get("sales_metrics", {})
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Rows × Cols", f"{tabular_data.get('row_count', 0)} × {tabular_data.get('column_count', 0)}")
        k2.metric(
            "Total Revenue",
            f"${metrics['total_revenue']:,.2f}" if "total_revenue" in metrics else "N/A",
        )
        k3.metric("Missing Values", tabular_data.get("total_missing_values", 0))
        k4.metric("Duplicates", tabular_data.get("duplicate_count", 0))

        if tabular_data.get("worksheets"):
            with st.expander(f"📑 Excel Worksheets ({tabular_data.get('worksheet_count', 0)})", expanded=False):
                ws_summary = [
                    {
                        "Worksheet": w["worksheet"],
                        "Primary": w["is_primary"],
                        "Rows": w["row_count"],
                        "Columns": w["column_count"],
                        "Missing": w["missing_values"],
                        "Duplicates": w["duplicate_rows"],
                    }
                    for w in tabular_data["worksheets"]
                ]
                st.dataframe(pd.DataFrame(ws_summary), width="stretch", hide_index=True)

        if tabular_data.get("preview_rows"):
            with st.expander("📋 Spreadsheet Data Preview", expanded=False):
                st.dataframe(pd.DataFrame(tabular_data["preview_rows"]), width="stretch", hide_index=True)

    if res.status == "COMPLETED":
        render_proof_of_value(res.proof_of_value)

    if res.memory.charts:
        st.markdown("### Interactive Charts")
        for idx, ch in enumerate(res.memory.charts):
            fig = pio.from_json(ch["plotly_json"])
            st.plotly_chart(fig, width="stretch", key=f"chart_{res.task_id}_{idx}")

    # Downloadable Artifacts (Updated Excel Workbook + Markdown/HTML Reports)
    valid_artifacts = [a for a in res.memory.artifacts if a.get("path") and Path(a["path"]).exists()]
    if valid_artifacts:
        st.markdown("### Downloadable Outputs (Workbook & Reports)")
        dl_cols = st.columns(len(valid_artifacts))
        for col, art in zip(dl_cols, valid_artifacts):
            p = Path(art["path"])
            col.download_button(
                label=art["label"],
                data=p.read_bytes(),
                file_name=p.name,
                mime=art["mime"],
                key=f"dl_{res.task_id}_{p.name}",
            )

    with st.expander("📜 Execution Logs (Secrets Redacted)", expanded=False):
        st.dataframe(pd.DataFrame(res.memory.logs), width="stretch")


# ---------------- Sidebar ----------------
with st.sidebar:
    st.markdown("## 🧭 TaskPilot AI")
    st.caption("Track 1: Autopilot Agent")
    st.markdown("---")
    nav_page = st.radio(
        "Navigation",
        [
            "Dashboard",
            "AI Agent",
            "File Analyzer",
            "Execution History",
            "Safety Center",
            "Settings",
            "About Project",
        ],
        label_visibility="collapsed",
    )
    st.markdown("---")
    st.caption(f"Mode: **{runtime_cfg.active_mode}**")
    st.caption(f"Tools: {len(registry.list_tools())} Registered")
    st.caption(f"User Scope: `{st.session_state.user_id}`")
    st.caption("Storage: SQLite Active")


# ---------------- Page: Dashboard ----------------
if nav_page == "Dashboard":
    st.markdown(
        """
        <div class='tp-card' style='border-left: 5px solid #243B64;'>
          <h2 style='margin:0 0 6px 0; color:#243B64;'>Welcome to TaskPilot AI — Track 1: Autopilot</h2>
          <p style='margin:0; color:#64748B;'>
            Autonomous multi-step Excel/CSV processing, workbook updating, report generation, and output file organization —
            with human-in-the-loop safety approvals, background job recovery, and persistent SQLite memory.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    render_mode_banner()
    st.write("")

    metrics = history_repo.get_dashboard_metrics()
    jobs_list = job_manager.list_jobs(limit=10)
    active_jobs_cnt = sum(1 for j in jobs_list if j["status"] in {"QUEUED", "RUNNING", "WAITING_FOR_APPROVAL"})

    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(
        f"<div class='tp-card'><div class='tp-kpi-label'>Total Tasks Executed</div>"
        f"<div class='tp-kpi-value'>{metrics['total_tasks']}</div></div>",
        unsafe_allow_html=True,
    )
    c2.markdown(
        f"<div class='tp-card'><div class='tp-kpi-label'>Successful Tasks</div>"
        f"<div class='tp-kpi-value' style='color:#16A36A;'>{metrics['successful_tasks']}</div></div>",
        unsafe_allow_html=True,
    )
    c3.markdown(
        f"<div class='tp-card'><div class='tp-kpi-label'>Pending Approvals</div>"
        f"<div class='tp-kpi-value' style='color:#E6A23C;'>{metrics['pending_approvals']}</div></div>",
        unsafe_allow_html=True,
    )
    c4.markdown(
        f"<div class='tp-card'><div class='tp-kpi-label'>Background Jobs Active</div>"
        f"<div class='tp-kpi-value' style='color:#5B8DEF;'>{active_jobs_cnt}</div></div>",
        unsafe_allow_html=True,
    )

    st.markdown("### Quick Launch — Autopilot Task")
    q_col1, q_col2 = st.columns([3, 1])
    with q_col1:
        dash_prompt = st.text_input(
            "Enter a task for TaskPilot AI",
            value=st.session_state.agent_prompt_input,
            key="dash_prompt_box",
        )
    with q_col2:
        st.write("")
        st.write("")
        run_from_dash = st.button("🚀 Execute Task", type="primary", width="stretch")

    if run_from_dash:
        try:
            with st.spinner("Planning, executing tools, and staging approvals..."):
                result = executor.run_task(
                    user_request=dash_prompt,
                    ai_provider=st.session_state.provider_override,
                    max_retries=st.session_state.max_retries,
                    user_id=st.session_state.user_id,
                )
            st.session_state.last_execution = result
            st.session_state.active_job_id = result.job_id
            render_execution_result(result)
        except (ValidationError, SafetyViolationError) as exc:
            st.error(f"Blocked: {exc}")

    # Approval Queue Shortcut on Dashboard
    pending_reqs = approval_mgr.list_requests(decision="PENDING")
    if pending_reqs:
        st.markdown(f"### 🛡️ Pending Approval Queue ({len(pending_reqs)})")
        for req in pending_reqs[:3]:
            with st.container(border=True):
                render_approval_box(req, key_prefix="dash")

    st.markdown("### Recent Activity")
    recent_tasks = history_repo.list_tasks(limit=8)
    if recent_tasks:
        summary_rows = [
            {
                "Task ID": t["task_id"],
                "Request": t["user_request"][:70] + ("..." if len(t["user_request"]) > 70 else ""),
                "Tools": ", ".join(t["tools_selected"]),
                "Status": t["status"],
                "Verification": t["verification_status"] or "-",
                "Updated": t["updated_at"],
            }
            for t in recent_tasks
        ]
        st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)
    else:
        st.info("No tasks executed yet. Click **Execute Task** above or open **AI Agent**.")


# ---------------- Page: AI Agent ----------------
elif nav_page == "AI Agent":
    st.title("🤖 Track 1 Autopilot — Autonomous AI Agent")
    render_mode_banner()
    st.write("")

    st.markdown("**Preset Demo Scenarios:**")
    p1, p2, p3, p4 = st.columns(4)
    if p1.button("📊 Excel Autopilot (Full)", width="stretch"):
        st.session_state.agent_prompt_input = (
            "Analyze this sales Excel sheet, calculate total revenue, identify the best-selling product, "
            "find missing and duplicate records, update the workbook with a summary sheet, "
            "generate a report and organize the output files."
        )
        st.rerun()
    if p2.button("📈 CSV Sales + Report", width="stretch"):
        st.session_state.agent_prompt_input = (
            "Analyze the sales dataset, calculate total revenue, identify missing values, "
            "find the top-selling product and generate a report."
        )
        st.rerun()
    if p3.button("📁 Safe File Organizer", width="stretch"):
        st.session_state.agent_prompt_input = "Organize files into categories in demo_workspace."
        st.rerun()
    if p4.button("📝 Summarize Strategy Brief", width="stretch"):
        st.session_state.agent_prompt_input = "Summarize sample_notes.txt and generate a report."
        st.rerun()

    col_left, col_right = st.columns([2, 1])
    with col_left:
        prompt_text = st.text_area(
            "Natural Language Task",
            value=st.session_state.agent_prompt_input,
            height=115,
        )
        exec_mode = st.radio(
            "Execution Mode",
            ["Run Immediately (Interactive)", "Queue in Background (SQLite Job Manager)"],
            horizontal=True,
        )
    with col_right:
        uploaded = st.file_uploader(
            "Upload Workspace File (.xlsx, .csv, .txt, .md)",
            type=["xlsx", "csv", "txt", "md"],
        )
        sample_choice = st.selectbox(
            "Or select sample workspace file",
            ["Auto-detect from prompt", "sample_sales.xlsx", "sample_sales.csv", "sample_notes.txt"],
        )

    if st.button("🚀 Execute Task", type="primary"):
        st.session_state.agent_prompt_input = prompt_text
        attached_path: Path | None = None
        try:
            if uploaded is not None:
                attached_path = save_uploaded_file_safely(uploaded)
            elif sample_choice != "Auto-detect from prompt":
                attached_path = SAMPLE_DATA_DIR / sample_choice

            if exec_mode.startswith("Queue in Background"):
                job, is_dup = job_manager.submit_job(
                    user_request=prompt_text,
                    attached_file_path=attached_path,
                    ai_provider=st.session_state.provider_override,
                    max_retries=st.session_state.max_retries,
                    user_id=st.session_state.user_id,
                    run_async=True,
                )
                st.session_state.active_job_id = job["job_id"]
                st.success(f"Background job `{job['job_id']}` queued! Monitor progress below or in **Execution History → Background Jobs**.")
            else:
                with st.spinner("Running 8-stage autonomous execution pipeline..."):
                    result = executor.run_task(
                        user_request=prompt_text,
                        attached_file_path=attached_path,
                        ai_provider=st.session_state.provider_override,
                        max_retries=st.session_state.max_retries,
                        user_id=st.session_state.user_id,
                    )
                st.session_state.last_execution = result
                st.session_state.active_job_id = result.job_id
        except (ValidationError, SafetyViolationError) as exc:
            st.error(f"Safety / Input Validation Error: {exc}")

    # Live Background Job Monitor Banner if a job is active
    if st.session_state.active_job_id:
        live_job = job_manager.get_job(st.session_state.active_job_id)
        if live_job:
            with st.container(border=True):
                j1, j2, j3 = st.columns([2, 2, 1])
                j1.markdown(f"**Tracked Job:** `{live_job['job_id']}` | Status: **{live_job['status']}**")
                j2.progress(
                    min(100, max(0, int(live_job.get("progress_pct", 0)))),
                    text=f"Step {live_job['current_step']} / {live_job['total_steps']} ({live_job['progress_pct']}%)",
                )
                if j3.button("🔄 Refresh Job Status"):
                    st.session_state.last_execution = executor._build_result_from_job(live_job)
                    st.rerun()
            if live_job["status"] in {"WAITING_FOR_APPROVAL", "COMPLETED", "FAILED", "REJECTED"}:
                st.session_state.last_execution = executor._build_result_from_job(live_job)

    if st.session_state.last_execution is not None:
        st.markdown("---")
        render_execution_result(st.session_state.last_execution)


# ---------------- Page: File Analyzer ----------------
elif nav_page == "File Analyzer":
    st.title("📂 Direct File & Workbook Tools")
    st.caption("Inspect Excel workbooks, CSV files, text documents, or preview File Organizer safely.")

    tab_xlsx, tab_csv, tab_txt, tab_org = st.tabs(
        ["Excel Analyzer (.xlsx)", "CSV Analyzer", "Text Summarizer", "File Organizer (Safe Preview)"]
    )

    with tab_xlsx:
        xlsx_upload = st.file_uploader("Upload Excel workbook (.xlsx)", type=["xlsx"], key="fa_xlsx_up")
        use_sample_xlsx = st.checkbox("Use built-in sample_sales.xlsx", value=True)
        if st.button("Analyze Excel Workbook", type="primary"):
            try:
                target = save_uploaded_file_safely(xlsx_upload) if xlsx_upload else (SAMPLE_DATA_DIR / "sample_sales.xlsx")
                if not xlsx_upload and not use_sample_xlsx:
                    st.warning("Upload an .xlsx file or enable sample_sales.xlsx.")
                else:
                    res = run_excel_analyzer(file_path=target)
                    st.success(res["summary"])
                    data = res["data"]
                    m = data.get("sales_metrics", {})
                    c1, c2, c3, c4 = st.columns(4)
                    c1.metric("Worksheets", data["worksheet_count"])
                    c2.metric("Primary Rows", data["row_count"])
                    c3.metric("Missing / Duplicates", f"{data['total_missing_values']} / {data['duplicate_count']}")
                    c4.metric("Total Revenue", f"${m.get('total_revenue', 0):,.2f}" if "total_revenue" in m else "N/A")
                    st.subheader("Worksheets Detected")
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "Worksheet": w["worksheet"],
                                    "Primary": w["is_primary"],
                                    "Rows": w["row_count"],
                                    "Cols": w["column_count"],
                                    "Missing": w["missing_values"],
                                    "Duplicates": w["duplicate_rows"],
                                }
                                for w in data["worksheets"]
                            ]
                        ),
                        width="stretch",
                        hide_index=True,
                    )
                    st.subheader(f"Primary Sheet Preview: `{data['primary_worksheet']}`")
                    st.dataframe(pd.DataFrame(data["preview_rows"]), width="stretch")
                    for idx, ch in enumerate(res["charts"]):
                        st.plotly_chart(pio.from_json(ch["plotly_json"]), width="stretch", key=f"fa_xlsx_ch_{idx}")
            except (ValidationError, SafetyViolationError, FileNotFoundError, ValueError) as exc:
                st.error(str(exc))

    with tab_csv:
        csv_upload = st.file_uploader("Upload CSV file", type=["csv"], key="fa_csv_up")
        use_sample_csv = st.checkbox("Use built-in sample_sales.csv", value=True)
        if st.button("Analyze CSV", type="primary"):
            try:
                target = save_uploaded_file_safely(csv_upload) if csv_upload else (SAMPLE_DATA_DIR / "sample_sales.csv")
                if not csv_upload and not use_sample_csv:
                    st.warning("Upload a CSV or enable sample_sales.csv.")
                else:
                    res = run_csv_analyzer(file_path=target)
                    st.success(res["summary"])
                    data = res["data"]
                    m = data.get("sales_metrics", {})
                    c1, c2, c3, c4 = st.columns(4)
                    c1.metric("Rows", data["row_count"])
                    c2.metric("Missing Values", data["total_missing_values"])
                    c3.metric("Duplicates", data["duplicate_count"])
                    c4.metric("Total Revenue", f"${m.get('total_revenue', 0):,.2f}" if "total_revenue" in m else "N/A")
                    st.subheader("Data Preview")
                    st.dataframe(pd.DataFrame(data["preview_rows"]), width="stretch")
                    if data.get("descriptive_stats"):
                        st.subheader("Descriptive Statistics")
                        st.dataframe(pd.DataFrame(data["descriptive_stats"]), width="stretch")
                    for idx, ch in enumerate(res["charts"]):
                        st.plotly_chart(pio.from_json(ch["plotly_json"]), width="stretch", key=f"fa_ch_{idx}")
            except (ValidationError, SafetyViolationError, FileNotFoundError) as exc:
                st.error(str(exc))

    with tab_txt:
        txt_upload = st.file_uploader("Upload TXT/MD file", type=["txt", "md"], key="fa_txt_up")
        inline_txt = st.text_area("Or paste text to summarize", height=120)
        if st.button("Summarize Text", type="primary"):
            try:
                if inline_txt.strip():
                    res = run_text_summarizer(text=inline_txt, ai_provider=st.session_state.provider_override)
                elif txt_upload is not None:
                    p = save_uploaded_file_safely(txt_upload)
                    res = run_text_summarizer(file_path=p, ai_provider=st.session_state.provider_override)
                else:
                    res = run_text_summarizer(
                        file_path=SAMPLE_DATA_DIR / "sample_notes.txt",
                        ai_provider=st.session_state.provider_override,
                    )
                st.success(res["summary"])
                d = res["data"]
                if d.get("untrusted_content_scan", {}).get("is_suspicious"):
                    st.warning(d["untrusted_content_scan"]["note"])
                st.caption(f"Method: {d['method']} • Words: {d['word_count']} • Reading time: ~{d['estimated_reading_minutes']} min")
                st.markdown(f"**Summary:** {d['executive_summary']}")
                st.markdown("**Key Points:**")
                for pt in d["key_points"]:
                    st.markdown(f"- {pt}")
            except (ValidationError, SafetyViolationError, FileNotFoundError) as exc:
                st.error(str(exc))

    with tab_org:
        st.info(f"Demo workspace directory: `{DEMO_ORGANIZE_DIR}`")
        col_a, col_b = st.columns(2)
        if col_a.button("Preview File Organization"):
            preview = run_file_organizer(directory_path=DEMO_ORGANIZE_DIR, dry_run=True)
            st.write(preview["summary"])
            moves = preview["data"].get("proposed_moves", [])
            if moves:
                st.dataframe(pd.DataFrame(moves), width="stretch")
                aid = approval_mgr.create_request(
                    task_id=None,
                    action_type="file_organizer_move",
                    target_path=str(DEMO_ORGANIZE_DIR),
                    proposed_changes=moves,
                )
                st.warning(f"Staged approval request `{aid}`. Approve or reject it in the **Safety Center**.")
        if col_b.button("Reset Demo Messy Folder"):
            ensure_demo_organize_workspace(reset=True)
            st.success("Demo workspace reset with mixed sample files.")


# ---------------- Page: Execution History ----------------
elif nav_page == "Execution History":
    st.title("📜 Execution History, Background Jobs & Agent Memory")
    tab_hist, tab_jobs, tab_mem = st.tabs(["Task History", "Background Jobs", "Persistent Agent Memory"])

    with tab_hist:
        status_filter = st.selectbox(
            "Filter by Status",
            ["ALL", "COMPLETED", "AWAITING_APPROVAL", "REJECTED", "FAILED"],
        )
        tasks = history_repo.list_tasks(limit=50, status_filter=status_filter)
        if not tasks:
            st.info("No matching execution records found.")
        else:
            for t in tasks:
                with st.expander(
                    f"[{t['status']}] `{t['task_id']}` — {t['user_request'][:80]} ({t['created_at']})"
                ):
                    details = history_repo.get_task_details(t["task_id"])
                    if details:
                        st.write(f"**Mode:** {details['mode']} | **Verification:** {details['verification_status']}")
                        st.write(f"**Tools Selected:** {', '.join(details['tools_selected'])}")
                        st.markdown("**Execution Plan:**")
                        st.json(details["execution_plan"])
                        if details["steps"]:
                            st.markdown("**Executed Steps:**")
                            st.dataframe(pd.DataFrame(details["steps"]), width="stretch")
                        st.markdown("**Final Result:**")
                        st.markdown(details["final_result"] or "_Pending_")

    with tab_jobs:
        j_filter = st.selectbox(
            "Job Status Filter",
            ["ALL", "QUEUED", "RUNNING", "WAITING_FOR_APPROVAL", "COMPLETED", "FAILED", "REJECTED"],
        )
        if st.button("🔁 Recover Interrupted Jobs"):
            recovered = job_manager.recover_interrupted_jobs(run_async=False)
            st.info(f"Recovered {len(recovered)} interrupted job(s)." if recovered else "No interrupted jobs found.")
        jobs = job_manager.list_jobs(status_filter=j_filter, limit=30)
        if jobs:
            job_rows = [
                {
                    "Job ID": j["job_id"],
                    "Task ID": j["task_id"],
                    "Status": j["status"],
                    "Progress": f"{j['current_step']}/{j['total_steps']} ({j['progress_pct']}%)",
                    "Pending Approval": j.get("pending_approval_id") or "-",
                    "Updated": j["updated_at"],
                }
                for j in jobs
            ]
            st.dataframe(pd.DataFrame(job_rows), width="stretch", hide_index=True)
        else:
            st.info("No background jobs recorded yet.")

    with tab_mem:
        st.caption(f"User-scoped persistent memory in SQLite (`user_id={st.session_state.user_id}`). No API keys or passwords are stored.")
        snap = memory_store.get_memory_snapshot(user_id=st.session_state.user_id)
        m1, m2 = st.columns(2)
        with m1:
            st.subheader("Frequently Used Operations")
            if snap["frequent_tools"]:
                st.dataframe(pd.DataFrame(snap["frequent_tools"]), width="stretch", hide_index=True)
            else:
                st.info("No tool usage recorded yet.")
        with m2:
            st.subheader("User Preferences")
            if snap["preferences"]:
                st.json(snap["preferences"])
            else:
                st.info("No saved workflow preferences yet.")

        st.subheader("Remembered Task Outcomes")
        if snap["recent_outcomes"]:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Task ID": o.get("task_id"),
                            "Status": o.get("status"),
                            "Tools": ", ".join(o.get("tools_used", [])),
                            "Request": str(o.get("user_request", ""))[:70],
                            "Recorded": o.get("recorded_at"),
                        }
                        for o in snap["recent_outcomes"]
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.info("No remembered task outcomes yet.")

        if st.button("🗑️ Clear User Memory"):
            deleted = memory_store.clear_memory(user_id=st.session_state.user_id)
            st.success(f"Cleared {deleted} memory record(s) for `{st.session_state.user_id}`.")
            st.rerun()


# ---------------- Page: Safety Center ----------------
elif nav_page == "Safety Center":
    st.title("🛡️ Safety & Approval Center")
    st.markdown(
        """
        <div class='tp-card'>
          <strong>Active Safety Guardrails:</strong>
          <ul>
            <li>Read-only file analysis by default; original uploaded files are NEVER overwritten or deleted.</li>
            <li>Human approval mandatory before creating updated Excel workbooks or moving output files.</li>
            <li>Workspace sandboxing & path traversal protection (blocks <code>.env</code>, <code>.git</code>, source dirs).</li>
            <li>Untrusted document instruction scanning neutralizes prompt injection embedded in uploaded files.</li>
            <li>No arbitrary <code>eval</code>, <code>exec</code>, or shell execution; secrets redacted in logs.</li>
          </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

    pending_reqs = approval_mgr.list_requests(decision="PENDING")
    st.subheader(f"Pending Approvals ({len(pending_reqs)})")
    if not pending_reqs:
        st.success("No pending file modification requests.")
    for req in pending_reqs:
        with st.container(border=True):
            render_approval_box(req, key_prefix="sc")

    st.subheader("Safety Audit Log")
    all_reqs = approval_mgr.list_requests(limit=30)
    if all_reqs:
        audit_rows = [
            {
                "Approval ID": r["approval_id"],
                "Task ID": r["task_id"] or "-",
                "Action": r["action_type"],
                "Decision": r["decision"],
                "Reason": r["reason"] or "-",
                "Created": r["created_at"],
                "Decided": r["decided_at"] or "-",
            }
            for r in all_reqs
        ]
        st.dataframe(pd.DataFrame(audit_rows), width="stretch", hide_index=True)
    else:
        st.info("No approval decisions recorded yet.")


# ---------------- Page: Settings ----------------
elif nav_page == "Settings":
    st.title("⚙️ Agent, Memory & Provider Settings")
    st.markdown(
        "Configure planning provider, retry limits, and user-scoped workflow preferences. "
        "API keys are read strictly from environment variables (`GEMINI_API_KEY`) and are never logged or stored in SQLite."
    )
    provider = st.selectbox(
        "AI Provider Mode",
        ["auto", "local", "gemini"],
        index=["auto", "local", "gemini"].index(st.session_state.provider_override),
        help="'auto' uses Gemini AI if GEMINI_API_KEY is set, otherwise runs Local Deterministic Mode.",
    )
    retries = st.slider("Max Tool Retries on Transient Error", min_value=0, max_value=5, value=st.session_state.max_retries)
    user_scope = st.text_input("User Memory Scope ID", value=st.session_state.user_id)
    pref_report_fmt = st.selectbox("Preferred Report Format", ["HTML + Markdown", "Markdown Only"])

    if st.button("Save Settings", type="primary"):
        st.session_state.provider_override = provider
        st.session_state.max_retries = retries
        st.session_state.user_id = user_scope.strip() or DEFAULT_USER_ID
        memory_store.set_preference("preferred_ai_provider", provider, user_id=st.session_state.user_id)
        memory_store.set_preference("preferred_report_format", pref_report_fmt, user_id=st.session_state.user_id)
        st.success("Runtime settings and persistent user preferences updated.")
        st.rerun()

    st.subheader(f"Registered Tools ({len(registry.list_tools())})")
    tool_rows = [
        {
            "Tool Name": t.name,
            "Display Name": t.display_name,
            "Mutating": t.is_mutating,
            "Requires Approval": t.requires_approval,
            "Permissions": ", ".join(t.permissions),
            "Description": t.description,
        }
        for t in registry.list_tools()
    ]
    st.dataframe(pd.DataFrame(tool_rows), width="stretch", hide_index=True)


# ---------------- Page: About Project ----------------
elif nav_page == "About Project":
    st.title("ℹ️ About TaskPilot AI (Track 1: Autopilot)")
    st.markdown(
        """
        **TaskPilot AI** was built for the **"Beyond the Chat Box – AI Agent Hackathon"** by Vlinder under **Track 1 – Autopilot**.

        ### Real-World Autopilot Workflow
        1. **Inspect & Analyze:** Validates and profiles multi-sheet Excel (`.xlsx`) and CSV datasets without modifying original files.
        2. **Stage Workbook Updates:** Prepares a formatted `Summary` worksheet alongside preserved original worksheets and requests explicit human approval.
        3. **Generate Reports & Organize Outputs:** Produces downloadable Markdown/HTML reports with interactive Plotly charts, organizes output files into clean category folders upon approval, and verifies every saved artifact on disk.
        4. **Recoverable & Auditable:** Persists tasks, background jobs, safety approvals, and user-scoped agent memory in SQLite.
        """
    )
