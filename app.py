"""NexaFlow AI — From Intent to Action. (Track 1: Autopilot Autonomous Agent)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.io as pio
import streamlit as st

from agent.conversation import ConversationEngine, build_activity_snapshot
from agent.executor import AgentExecutor
from agent.job_manager import BackgroundJobManager
from config import (
    ALLOWED_READ_EXTENSIONS,
    APP_NAME,
    APP_TAGLINE,
    DEFAULT_USER_ID,
    DEMO_ORGANIZE_DIR,
    LOGO_ICON_PNG,
    SAMPLE_DATA_DIR,
    THEME,
    UPLOADS_DIR,
    get_runtime_config,
)
from database.conversations import ConversationRepository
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
from ui.components import (
    apply_dark_plotly_theme,
    get_logo_data_uri,
    render_app_header,
    render_approval_card,
    render_chat_message,
    render_compact_activity_panel,
)
from ui.styles import inject_premium_css
from utils.helpers import (
    ensure_demo_organize_workspace,
    ensure_sample_sales_workbook,
    list_recent_generated_files,
)

# Seed safe demo workspace and multi-sheet sample Excel workbook on startup
ensure_demo_organize_workspace(reset=False)
ensure_sample_sales_workbook(force=False)

st.set_page_config(
    page_title=f"{APP_NAME} — {APP_TAGLINE}",
    page_icon=str(LOGO_ICON_PNG) if LOGO_ICON_PNG.exists() else "✦",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_premium_css()


def init_session_state() -> None:
    if "provider_override" not in st.session_state:
        st.session_state.provider_override = "auto"
    if "max_retries" not in st.session_state:
        st.session_state.max_retries = 2
    if "user_id" not in st.session_state:
        st.session_state.user_id = DEFAULT_USER_ID
    if "nav_page" not in st.session_state:
        st.session_state.nav_page = "💬 Chat"
    if "active_conversation_id" not in st.session_state:
        st.session_state.active_conversation_id = None
    if "last_execution" not in st.session_state:
        st.session_state.last_execution = None
    if "active_job_id" not in st.session_state:
        st.session_state.active_job_id = None
    if "recovered_on_boot" not in st.session_state:
        st.session_state.recovered_on_boot = False
    if "run_bg_mode" not in st.session_state:
        st.session_state.run_bg_mode = False
    if "stop_requested" not in st.session_state:
        st.session_state.stop_requested = False


init_session_state()

conv_repo = ConversationRepository()
conv_engine = ConversationEngine()
executor = AgentExecutor(max_retries=st.session_state.max_retries)
job_manager = BackgroundJobManager()
history_repo = HistoryRepository()
approval_mgr = ApprovalManager()
memory_store = PersistentMemoryStore()
registry = ToolRegistry()

# Recover interrupted QUEUED/RUNNING jobs on session start (never auto-approves gated actions)
if not st.session_state.recovered_on_boot:
    job_manager.recover_interrupted_jobs(run_async=True)
    st.session_state.recovered_on_boot = True

# Restore or create initial conversation from SQLite
existing_convs = conv_repo.list_conversations(user_id=st.session_state.user_id, limit=40)
if st.session_state.active_conversation_id is None:
    if existing_convs:
        st.session_state.active_conversation_id = existing_convs[0]["conversation_id"]
    else:
        fresh = conv_repo.create_conversation(user_id=st.session_state.user_id, title="New Conversation")
        st.session_state.active_conversation_id = fresh["conversation_id"]

runtime_cfg = get_runtime_config(
    preferred_provider=st.session_state.provider_override,
    max_retries=st.session_state.max_retries,
)


def save_uploaded_bytes_safely(filename: str, data: bytes) -> Path:
    safe_name = validate_file_upload(
        filename=filename,
        size_bytes=len(data),
        allowed_extensions=ALLOWED_READ_EXTENSIONS,
    )
    dest = ensure_within_workspace(UPLOADS_DIR / safe_name, allow_write=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def save_uploaded_file_safely(uploaded_file) -> Path:
    return save_uploaded_bytes_safely(uploaded_file.name, uploaded_file.getvalue())


def _start_new_chat_and_maybe_run(prompt_text: str | None = None) -> None:
    new_conv = conv_repo.create_conversation(
        user_id=st.session_state.user_id,
        title="New Conversation",
    )
    st.session_state.active_conversation_id = new_conv["conversation_id"]
    st.session_state.last_execution = None
    st.session_state.active_job_id = None
    st.session_state.nav_page = "💬 Chat"
    if prompt_text:
        _process_chat_submission(prompt_text)


def _process_chat_submission(prompt_text: str, uploaded_path: Path | None = None) -> None:
    cid = st.session_state.active_conversation_id
    with st.spinner("NexaFlow AI is understanding, planning, and executing..."):
        turn_out = conv_engine.handle_user_turn(
            conversation_id=cid,
            user_text=prompt_text,
            uploaded_file_path=uploaded_path,
            user_id=st.session_state.user_id,
            ai_provider=st.session_state.provider_override,
            max_retries=st.session_state.max_retries,
            run_async=st.session_state.run_bg_mode,
        )
    if turn_out.get("execution_result") is not None:
        res = turn_out["execution_result"]
        st.session_state.last_execution = res
        st.session_state.active_job_id = res.job_id
    elif turn_out.get("job") is not None:
        st.session_state.active_job_id = turn_out["job"]["job_id"]
        st.session_state.last_execution = None


def _handle_approve(approval_id: str) -> None:
    cid = st.session_state.active_conversation_id
    out = conv_engine.handle_approval_in_conversation(
        conversation_id=cid,
        approval_id=approval_id,
        approved=True,
    )
    if out.get("execution_result") is not None:
        st.session_state.last_execution = out["execution_result"]
        st.session_state.active_job_id = out["execution_result"].job_id
    st.rerun()


def _handle_reject(approval_id: str) -> None:
    cid = st.session_state.active_conversation_id
    conv_engine.handle_approval_in_conversation(
        conversation_id=cid,
        approval_id=approval_id,
        approved=False,
    )
    if st.session_state.active_job_id:
        j = job_manager.get_job(st.session_state.active_job_id)
        if j:
            st.session_state.last_execution = executor._build_result_from_job(j)
    st.rerun()


# ---------------- Left Sidebar (#191F38) ----------------
with st.sidebar:
    sidebar_logo = get_logo_data_uri(size_px=38)
    st.markdown(
        f"""
        <div class='nf-brand'>
          {sidebar_logo}
          <div>
            <div class='nf-brand-title'>{APP_NAME}</div>
            <div class='nf-brand-sub'>{APP_TAGLINE}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("＋ New Chat", type="primary", width="stretch"):
        _start_new_chat_and_maybe_run()
        st.rerun()

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

    nav_items = [
        "💬 Chat",
        "📊 Dashboard",
        "📁 Files & Data Workspace",
        "📜 Activity History",
        "🛡️ Safety Center",
        "⚙️ Settings",
    ]
    selected_page = st.radio(
        "Navigation",
        nav_items,
        index=nav_items.index(st.session_state.nav_page) if st.session_state.nav_page in nav_items else 0,
        label_visibility="collapsed",
    )
    if selected_page != st.session_state.nav_page:
        st.session_state.nav_page = selected_page

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
    search_q = st.text_input(
        "Search conversations",
        placeholder="Search conversations...",
        label_visibility="collapsed",
    )
    st.caption("Recent Conversations")
    convs_to_show = conv_repo.list_conversations(
        user_id=st.session_state.user_id,
        search_query=search_q,
        limit=10,
    )
    for conv_item in convs_to_show:
        cid = conv_item["conversation_id"]
        is_current = cid == st.session_state.active_conversation_id
        prefix = "▸ " if is_current else "• "
        label = f"{prefix}{conv_item['title'][:26]}"
        btn_type = "primary" if is_current else "secondary"
        if st.button(label, key=f"conv_nav_{cid}", type=btn_type, width="stretch"):
            st.session_state.active_conversation_id = cid
            st.session_state.nav_page = "💬 Chat"
            st.session_state.active_job_id = conv_item.get("last_job_id")
            if conv_item.get("last_job_id"):
                j = job_manager.get_job(conv_item["last_job_id"])
                st.session_state.last_execution = executor._build_result_from_job(j) if j else None
            else:
                st.session_state.last_execution = None
            st.rerun()

    st.markdown(
        f"""
        <div class='nf-user-footer'>
          <div><strong>{st.session_state.user_id}</strong> • Track 1 Autopilot</div>
          <div style='margin-top:2px;color:{THEME["secondary_accent"]};'>{runtime_cfg.active_mode}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


nav_page = st.session_state.nav_page


# ---------------- Page 1 (Primary): Chat ----------------
if nav_page == "💬 Chat":
    active_conv = conv_repo.get_conversation(st.session_state.active_conversation_id)
    if not active_conv:
        active_conv = conv_repo.create_conversation(user_id=st.session_state.user_id)
        st.session_state.active_conversation_id = active_conv["conversation_id"]

    render_app_header(
        title=APP_NAME,
        subtitle=f"{APP_TAGLINE} • Autonomous Execution Workspace",
        runtime_cfg=runtime_cfg,
    )

    if active_conv.get("attached_file_path"):
        fname = Path(active_conv["attached_file_path"]).name
        st.markdown(f"<span class='nf-file-chip'>📎 Active File: {fname}</span>", unsafe_allow_html=True)

    messages = conv_repo.list_messages(active_conv["conversation_id"])

    live_job = job_manager.get_job(active_conv["last_job_id"]) if active_conv.get("last_job_id") else None
    if st.session_state.last_execution is not None and (
        not live_job or st.session_state.last_execution.job_id == live_job.get("job_id")
    ):
        activity_snap = build_activity_snapshot(job=live_job, result=st.session_state.last_execution)
    else:
        activity_snap = build_activity_snapshot(job=live_job, result=None)

    if messages or activity_snap.get("status") != "IDLE":
        render_compact_activity_panel(activity_snap)

    if not messages:
        welcome_logo = get_logo_data_uri(size_px=56)
        st.markdown(
            f"""
            <div class='nf-welcome-hero'>
              <div style='display:flex;justify-content:center;'>{welcome_logo}</div>
              <div class='nf-welcome-heading'>What can I help you get done?</div>
              <p class='nf-welcome-sub'>
                NexaFlow AI executes real tasks—not just answers questions. Describe an objective or upload a file,
                and I will plan steps, run verified tools, pause for your approval, and deliver completed outputs.
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        suggestions = [
            (
                "📊 Analyze Excel",
                "Analyze sample_sales.xlsx, calculate total revenue, identify the best-selling product, find missing values and duplicates, create a summary sheet, generate a report and organize the output files.",
            ),
            (
                "📄 Generate a Report",
                "Analyze sample_sales.csv, calculate total revenue and average sales, and generate a report.",
            ),
            (
                "📁 Organize Files",
                "Organize files into categories in demo_workspace.",
            ),
            (
                "📝 Summarize a Document",
                "Summarize sample_notes.txt and extract key points.",
            ),
        ]
        c_row = st.columns(4)
        for idx, (card_label, card_prompt) in enumerate(suggestions):
            if c_row[idx].button(card_label, key=f"sug_{idx}", width="stretch"):
                try:
                    _process_chat_submission(card_prompt)
                    st.rerun()
                except (ValidationError, SafetyViolationError) as exc:
                    st.error(str(exc))

        with st.expander("Example Multi-Turn Workflows", expanded=False):
            st.markdown(
                "- **Interactive Workbook Flow:** Type *\"Analyze my sales Excel.\"* → upload `.xlsx` → say *\"Also generate a summary sheet.\"* → approve and download.\n"
                "- **Full Autopilot Pipeline:** Click **Analyze Excel** above to analyze `sample_sales.xlsx`, preview `Summary` sheet, generate `.md`/`.html` reports, organize output files, and verify on disk.\n"
                "- **Safe Math & Document Summary:** Try *\"Calculate (4350 + 5800 + 2900) / 3 + sqrt(144)\"* or attach a `.txt` file."
            )
    else:
        for msg in messages:
            def _retry_msg(mid: str, cid: str = active_conv["conversation_id"]) -> None:
                msgs_now = conv_repo.list_messages(cid)
                last_user = next((m for m in reversed(msgs_now) if m["role"] == "user"), None)
                if last_user:
                    _process_chat_submission(last_user["content"])
                    st.rerun()

            render_chat_message(
                msg=msg,
                approval_mgr=approval_mgr,
                on_approve=_handle_approve,
                on_reject=_handle_reject,
                on_retry=_retry_msg,
            )

        if live_job and live_job["status"] in {"QUEUED", "RUNNING"}:
            with st.container(border=True):
                b1, b2 = st.columns([3.5, 1])
                b1.progress(
                    min(100, max(0, int(live_job.get("progress_pct", 0)))),
                    text=f"Running job `{live_job['job_id']}` ({live_job['current_step']}/{live_job['total_steps']})",
                )
                if b2.button("Sync Result", width="stretch"):
                    res = executor._build_result_from_job(live_job)
                    conv_engine._record_execution_result_message(active_conv["conversation_id"], res)
                    st.session_state.last_execution = res
                    st.rerun()

    with st.popover("📎 Workspace Options", width="content"):
        sample_pick = st.selectbox(
            "Quick-attach sample file",
            ["None", "sample_sales.xlsx", "sample_sales.csv", "sample_notes.txt"],
        )
        if st.button("Attach Sample to Chat", width="stretch") and sample_pick != "None":
            conv_repo.update_conversation(
                active_conv["conversation_id"],
                attached_file_path=str(SAMPLE_DATA_DIR / sample_pick),
            )
            st.rerun()
        st.session_state.run_bg_mode = st.checkbox(
            "Run in background queue",
            value=st.session_state.run_bg_mode,
        )

    is_running = bool(live_job and live_job["status"] in {"QUEUED", "RUNNING"})
    chat_payload = st.chat_input(
        "Message NexaFlow AI...",
        key=f"chat_composer_{active_conv['conversation_id']}",
        accept_file=True,
        file_type=["xlsx", "csv", "txt", "md", "json"],
        submit_mode="stop" if is_running else "submit",
    )

    if chat_payload is not None:
        if is_running:
            st.session_state.stop_requested = True
            st.info("Stop signal recorded for background monitor.")
        else:
            if isinstance(chat_payload, str):
                user_text = chat_payload
                attached_files = []
            else:
                user_text = getattr(chat_payload, "text", "") or ""
                attached_files = list(getattr(chat_payload, "files", []) or [])

            saved_upload: Path | None = None
            try:
                if attached_files:
                    saved_upload = save_uploaded_file_safely(attached_files[0])
                    st.toast(f"Uploaded `{saved_upload.name}`")
                _process_chat_submission(user_text, uploaded_path=saved_upload)
                st.rerun()
            except (ValidationError, SafetyViolationError) as exc:
                st.error(f"Safety / Validation Error: {exc}")


# ---------------- Page 2: Dashboard ----------------
elif nav_page == "📊 Dashboard":
    render_app_header(
        title="Operations Dashboard",
        subtitle=f"{APP_NAME} live metrics, execution analytics, and generated artifacts from SQLite.",
        runtime_cfg=runtime_cfg,
    )

    # System Status & Quick Actions
    qa_l, qa_1, qa_2, qa_3 = st.columns([2.2, 1, 1, 1])
    with qa_l:
        gemini_state = (
            f"Gemini API Configured ({runtime_cfg.gemini_model})"
            if runtime_cfg.has_gemini_key
            else "Local Deterministic Mode (No API Key)"
        )
        st.markdown(
            f"<div class='nf-card' style='padding:12px 16px;margin-bottom:0;'>"
            f"<strong>System Status:</strong> <span style='color:{THEME['success']};'>● Operational</span> &nbsp;|&nbsp; "
            f"<span class='nf-meta'>{gemini_state} • SQLite Active</span></div>",
            unsafe_allow_html=True,
        )
    if qa_1.button("＋ New Task", type="primary", width="stretch"):
        _start_new_chat_and_maybe_run()
        st.rerun()
    if qa_2.button("📊 Analyze Excel", width="stretch"):
        _start_new_chat_and_maybe_run(
            "Analyze sample_sales.xlsx, calculate total revenue, identify the best-selling product, "
            "find missing values and duplicates, create a summary sheet, generate a report and organize the output files."
        )
        st.rerun()
    if qa_3.button("📁 Organize Files", width="stretch"):
        _start_new_chat_and_maybe_run("Organize files into categories in demo_workspace.")
        st.rerun()

    st.write("")
    metrics = history_repo.get_dashboard_metrics()

    # 6 Meaningful KPI Cards
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    kpis = [
        ("Total Tasks", str(metrics["total_tasks"]), THEME["text"], "All persisted runs"),
        ("Completed", str(metrics["successful_tasks"]), THEME["success"], "Verified outputs"),
        ("Failed", str(metrics["failed_tasks"]), THEME["danger"], "Error or blocked"),
        ("Pending Approvals", str(metrics["pending_approvals"]), THEME["warning"], "Human gate active"),
        ("Success Rate", f"{metrics['success_rate_pct']}%", THEME["secondary_accent"], "Completed / finished"),
        ("Est. Time Saved*", f"{metrics['estimated_time_saved_minutes']}m", THEME["primary"], f"{metrics['total_execution_seconds']}s actual"),
    ]
    for col, (lbl, val, color, sub) in zip((k1, k2, k3, k4, k5, k6), kpis):
        col.markdown(
            f"<div class='nf-card' style='padding:14px 14px;'>"
            f"<div class='nf-kpi-label'>{lbl}</div>"
            f"<div class='nf-kpi-value' style='color:{color};font-size:24px;'>{val}</div>"
            f"<div class='nf-kpi-sub'>{sub}</div></div>",
            unsafe_allow_html=True,
        )

    st.caption("*Estimated Time Saved is calculated strictly from completed SQLite tasks vs. documented manual spreadsheet/reporting baselines.")

    # Pending Approvals Shortcut
    pending_reqs = approval_mgr.list_requests(decision="PENDING")
    if pending_reqs:
        st.subheader(f"Pending Approvals ({len(pending_reqs)})")
        for req in pending_reqs[:3]:
            render_approval_card(req, on_approve=_handle_approve, on_reject=_handle_reject, key_prefix="dash")

    # Charts: Tasks Over Time & Tool Usage Distribution
    ch_l, ch_r = st.columns(2)
    with ch_l:
        st.subheader("Tasks Executed Over Time")
        time_rows = history_repo.get_tasks_over_time()
        if time_rows:
            df_time = pd.DataFrame(time_rows)
            fig_t = px.bar(
                df_time,
                x="day",
                y=["completed", "failed"],
                barmode="stack",
                color_discrete_map={"completed": THEME["success"], "failed": THEME["danger"]},
                labels={"day": "Date (UTC)", "value": "Tasks", "variable": "Outcome"},
            )
            fig_t.update_layout(margin=dict(l=16, r=16, t=20, b=16), height=290)
            st.plotly_chart(apply_dark_plotly_theme(fig_t), width="stretch")
        else:
            st.markdown("<div class='nf-empty-state'>No task execution history yet. Run a task in Chat to populate trends.</div>", unsafe_allow_html=True)

    with ch_r:
        st.subheader("Tool Usage Distribution")
        tool_dist = history_repo.get_tool_usage_distribution()
        if tool_dist:
            df_tools = pd.DataFrame(tool_dist)
            fig_u = px.bar(
                df_tools,
                x="tool",
                y="executions",
                color_discrete_sequence=[THEME["primary"]],
                labels={"tool": "Tool", "executions": "Executions"},
            )
            fig_u.update_layout(margin=dict(l=16, r=16, t=20, b=16), height=290)
            st.plotly_chart(apply_dark_plotly_theme(fig_u), width="stretch")
        else:
            st.markdown("<div class='nf-empty-state'>No tool executions recorded yet.</div>", unsafe_allow_html=True)

    # Recent Executions + Activity Feed
    ex_col, feed_col = st.columns([1.35, 1.0])
    with ex_col:
        st.subheader("Recent Executions")
        recent_tasks = history_repo.list_tasks(limit=10)
        if recent_tasks:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Task ID": t["task_id"],
                            "Request": t["user_request"][:55] + ("..." if len(t["user_request"]) > 55 else ""),
                            "Status": t["status"],
                            "Verification": t["verification_status"] or "-",
                            "Timestamp": t["updated_at"],
                        }
                        for t in recent_tasks
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.markdown("<div class='nf-empty-state'>No executed tasks found in SQLite.</div>", unsafe_allow_html=True)

    with feed_col:
        st.subheader("Agent Activity Feed")
        feed_rows = history_repo.get_recent_activity_feed(limit=8)
        if feed_rows:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Tool": f["tool_name"],
                            "Status": f["status"],
                            "ms": f["duration_ms"],
                            "Time": f["created_at"][11:19],
                        }
                        for f in feed_rows
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.markdown("<div class='nf-empty-state'>No recent step activity yet.</div>", unsafe_allow_html=True)

    # Recent Generated Files
    st.subheader("Recent Generated Files")
    gen_files = list_recent_generated_files(limit=8)
    if gen_files:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Filename": g["name"],
                        "Type": g["type"],
                        "Size (KB)": g["size_kb"],
                        "Modified": g["modified"],
                        "Workspace Path": g["path"],
                    }
                    for g in gen_files
                ]
            ),
            width="stretch",
            hide_index=True,
        )
    else:
        st.markdown("<div class='nf-empty-state'>No generated workbooks or reports on disk yet.</div>", unsafe_allow_html=True)


# ---------------- Page 3: Files & Data Workspace ----------------
elif nav_page == "📁 Files & Data Workspace":
    render_app_header(
        title="Files & Data Workspace",
        subtitle="Upload and inspect Excel workbooks, CSV datasets, documents, or preview safe file organization.",
        runtime_cfg=runtime_cfg,
    )

    tab_xlsx, tab_csv, tab_txt, tab_org = st.tabs(
        ["Excel (.xlsx)", "CSV (.csv)", "Document (.txt / .md)", "Organize Preview"]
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
                    c2.metric("Rows", data["row_count"])
                    c3.metric("Missing / Duplicates", f"{data['total_missing_values']} / {data['duplicate_count']}")
                    c4.metric("Total Revenue", f"${m.get('total_revenue', 0):,.2f}" if "total_revenue" in m else "N/A")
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
                    st.dataframe(pd.DataFrame(data["preview_rows"]), width="stretch")
                    for idx, ch in enumerate(res["charts"]):
                        fig = apply_dark_plotly_theme(pio.from_json(ch["plotly_json"]))
                        st.plotly_chart(fig, width="stretch", key=f"fa_xlsx_ch_{idx}")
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
                    st.dataframe(pd.DataFrame(data["preview_rows"]), width="stretch")
                    for idx, ch in enumerate(res["charts"]):
                        fig = apply_dark_plotly_theme(pio.from_json(ch["plotly_json"]))
                        st.plotly_chart(fig, width="stretch", key=f"fa_ch_{idx}")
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
                st.markdown(f"**Summary:** {d['executive_summary']}")
                for pt in d["key_points"]:
                    st.markdown(f"- {pt}")
            except (ValidationError, SafetyViolationError, FileNotFoundError) as exc:
                st.error(str(exc))

    with tab_org:
        st.caption(f"Workspace folder: `{DEMO_ORGANIZE_DIR}`")
        col_a, col_b = st.columns(2)
        if col_a.button("Preview File Organization", type="primary"):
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
                st.warning(f"Staged approval `{aid}`. Approve or reject in **Safety Center**.")
            else:
                st.markdown("<div class='nf-empty-state'>All files in demo_workspace are already organized. Click Reset Demo Messy Folder to test again.</div>", unsafe_allow_html=True)
        if col_b.button("Reset Demo Messy Folder"):
            ensure_demo_organize_workspace(reset=True)
            st.success("Demo workspace reset.")


# ---------------- Page 4: Activity History ----------------
elif nav_page == "📜 Activity History":
    render_app_header(
        title="Activity History",
        subtitle="Searchable execution records, multi-turn conversations, background jobs, and persistent user memory.",
        runtime_cfg=runtime_cfg,
    )

    tab_hist, tab_convs, tab_jobs, tab_mem = st.tabs(
        ["Tasks", "Conversations", "Background Jobs", "Agent Memory"]
    )

    with tab_hist:
        f1, f2 = st.columns([2, 1])
        task_search = f1.text_input("Search tasks", placeholder="Search request or task ID...")
        status_filter = f2.selectbox(
            "Status",
            ["ALL", "COMPLETED", "AWAITING_APPROVAL", "REJECTED", "FAILED"],
        )
        tasks = history_repo.list_tasks(limit=50, status_filter=status_filter)
        if task_search.strip():
            q_low = task_search.strip().lower()
            tasks = [
                t for t in tasks
                if q_low in t["user_request"].lower() or q_low in t["task_id"].lower()
            ]
        if not tasks:
            st.markdown("<div class='nf-empty-state'>No matching task execution records found.</div>", unsafe_allow_html=True)
        else:
            for t in tasks:
                with st.expander(f"[{t['status']}] `{t['task_id']}` — {t['user_request'][:78]} ({t['created_at']})"):
                    details = history_repo.get_task_details(t["task_id"])
                    if details:
                        st.write(f"**Mode:** {details['mode']} | **Verification:** {details['verification_status']}")
                        st.write(f"**Tools:** {', '.join(details['tools_selected'])}")
                        if details["steps"]:
                            st.dataframe(pd.DataFrame(details["steps"]), width="stretch", hide_index=True)
                        if details["logs"]:
                            st.dataframe(pd.DataFrame(details["logs"]), width="stretch", hide_index=True)
                        st.markdown(details["final_result"] or "_Pending_")

    with tab_convs:
        all_convs = conv_repo.list_conversations(user_id=st.session_state.user_id, limit=40)
        if not all_convs:
            st.markdown("<div class='nf-empty-state'>No conversations saved yet.</div>", unsafe_allow_html=True)
        else:
            for cv in all_convs:
                msgs = conv_repo.list_messages(cv["conversation_id"])
                with st.expander(f"💬 {cv['title']} — `{cv['status']}` ({len(msgs)} message(s) • {cv['updated_at']})"):
                    for m in msgs:
                        st.markdown(f"**{m['role'].upper()}**: {m['content'][:220]}")
                    if st.button("Open Conversation", key=f"open_cv_{cv['conversation_id']}", type="primary"):
                        st.session_state.active_conversation_id = cv["conversation_id"]
                        st.session_state.nav_page = "💬 Chat"
                        st.rerun()

    with tab_jobs:
        j_filter = st.selectbox(
            "Job Status",
            ["ALL", "QUEUED", "RUNNING", "WAITING_FOR_APPROVAL", "COMPLETED", "FAILED", "REJECTED"],
        )
        if st.button("Recover Interrupted Jobs"):
            recovered = job_manager.recover_interrupted_jobs(run_async=False)
            st.info(f"Recovered {len(recovered)} job(s)." if recovered else "No interrupted jobs found.")
        jobs = job_manager.list_jobs(status_filter=j_filter, limit=30)
        if jobs:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Job ID": j["job_id"],
                            "Task ID": j["task_id"],
                            "Status": j["status"],
                            "Progress": f"{j['current_step']}/{j['total_steps']} ({j['progress_pct']}%)",
                            "Approval": j.get("pending_approval_id") or "-",
                            "Updated": j["updated_at"],
                        }
                        for j in jobs
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.markdown("<div class='nf-empty-state'>No background jobs recorded yet.</div>", unsafe_allow_html=True)

    with tab_mem:
        snap = memory_store.get_memory_snapshot(user_id=st.session_state.user_id)
        m1, m2 = st.columns(2)
        with m1:
            st.subheader("Frequently Used Tools")
            if snap["frequent_tools"]:
                st.dataframe(pd.DataFrame(snap["frequent_tools"]), width="stretch", hide_index=True)
            else:
                st.markdown("<div class='nf-empty-state'>No tool usage recorded yet.</div>", unsafe_allow_html=True)
        with m2:
            st.subheader("Saved Preferences")
            if snap["preferences"]:
                st.json(snap["preferences"])
            else:
                st.markdown("<div class='nf-empty-state'>No saved preferences yet.</div>", unsafe_allow_html=True)

        st.subheader("Remembered Outcomes")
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
            st.markdown("<div class='nf-empty-state'>No remembered task outcomes yet.</div>", unsafe_allow_html=True)

        if st.button("Clear User Memory"):
            deleted = memory_store.clear_memory(user_id=st.session_state.user_id)
            st.success(f"Cleared {deleted} memory record(s) for `{st.session_state.user_id}`.")
            st.rerun()


# ---------------- Page 5: Safety Center ----------------
elif nav_page == "🛡️ Safety Center":
    render_app_header(
        title="Safety Center",
        subtitle="Human-in-the-loop approvals, permission rules, and audit history.",
        runtime_cfg=runtime_cfg,
    )

    st.markdown(
        """
        <div class='nf-card'>
          <strong>Workspace & Execution Guardrails</strong>
          <ul style='margin-bottom:0;'>
            <li>Original uploaded files are read-only and never overwritten or deleted.</li>
            <li>Human approval is mandatory before creating updated Excel workbooks or moving files.</li>
            <li>Path traversal, arbitrary <code>eval</code>/<code>exec</code>, and shell commands are blocked.</li>
            <li>Untrusted document instructions are neutralized; API keys are redacted from logs.</li>
          </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

    pending_reqs = approval_mgr.list_requests(decision="PENDING")
    st.subheader(f"Pending Approvals ({len(pending_reqs)})")
    if not pending_reqs:
        st.markdown("<div class='nf-empty-state'>No pending file modification requests.</div>", unsafe_allow_html=True)
    for req in pending_reqs:
        render_approval_card(req, on_approve=_handle_approve, on_reject=_handle_reject, key_prefix="sc")

    st.subheader("Approval & Audit History")
    all_reqs = approval_mgr.list_requests(limit=30)
    if all_reqs:
        st.dataframe(
            pd.DataFrame(
                [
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
            ),
            width="stretch",
            hide_index=True,
        )
    else:
        st.markdown("<div class='nf-empty-state'>No approval events recorded yet.</div>", unsafe_allow_html=True)


# ---------------- Page 6: Settings (includes About Project) ----------------
elif nav_page == "⚙️ Settings":
    render_app_header(
        title="Settings",
        subtitle=f"Configure AI provider, execution preferences, workspace tools, and {APP_NAME} details.",
        runtime_cfg=runtime_cfg,
    )

    tab_ai, tab_ws, tab_about = st.tabs(["AI & Execution", "Workspace & Tools", "About NexaFlow AI"])

    with tab_ai:
        st.markdown(
            f"**Gemini API Status:** {'✅ Configured in environment' if runtime_cfg.has_gemini_key else '⚠️ Not configured (Local Deterministic Mode active)'}"
        )
        provider = st.selectbox(
            "AI Provider Mode",
            ["auto", "local", "gemini"],
            index=["auto", "local", "gemini"].index(st.session_state.provider_override),
        )
        retries = st.slider("Max Retries", min_value=0, max_value=5, value=st.session_state.max_retries)
        user_scope = st.text_input("User Profile Scope", value=st.session_state.user_id)
        pref_report_fmt = st.selectbox("Preferred Report Format", ["HTML + Markdown", "Markdown Only"])

        if st.button("Save Preferences", type="primary"):
            st.session_state.provider_override = provider
            st.session_state.max_retries = retries
            st.session_state.user_id = user_scope.strip() or DEFAULT_USER_ID
            memory_store.set_preference("preferred_ai_provider", provider, user_id=st.session_state.user_id)
            memory_store.set_preference("preferred_report_format", pref_report_fmt, user_id=st.session_state.user_id)
            st.success("Preferences saved.")
            st.rerun()

    with tab_ws:
        st.caption(f"Authorized Workspace Root: `{runtime_cfg.workspace_root}`")
        st.subheader(f"Registered Tools ({len(registry.list_tools())})")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Tool": t.name,
                        "Mutating": t.is_mutating,
                        "Approval": t.requires_approval,
                        "Permissions": ", ".join(t.permissions),
                        "Description": t.description,
                    }
                    for t in registry.list_tools()
                ]
            ),
            width="stretch",
            hide_index=True,
        )

    with tab_about:
        st.subheader(f"About {APP_NAME} — {APP_TAGLINE}")
        st.markdown(
            f"""
            **{APP_NAME}** is an autonomous conversational AI agent built for the **"Beyond the Chat Box – AI Agent Hackathon"** by Vlinder (**Track 1 – Autopilot**).

            - **Problem:** Standard chatbots only give text advice instead of safely executing multi-step spreadsheet, reporting, and file workflows.
            - **Architecture:** Multi-turn Conversation Engine (`agent/conversation.py`), Planner (`agent/planner.py`), Checkpointed Executor & Background Jobs (`agent/executor.py`, `agent/job_manager.py`), 8-Tool Registry (`tools/`), Safety Layer (`safety/`), and SQLite persistence (`database/`).
            - **Stack:** Python, Streamlit, Pandas, NumPy, OpenPyXL, Plotly, SQLite, and optional Google Gemini API.
            """
        )
