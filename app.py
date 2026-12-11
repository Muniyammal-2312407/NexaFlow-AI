"""TaskPilot AI — Premium Conversational Autonomous AI Agent (Track 1: Autopilot)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.io as pio
import streamlit as st

from agent.conversation import ConversationEngine, build_activity_snapshot
from agent.executor import AgentExecutor
from agent.job_manager import BackgroundJobManager
from config import (
    ALLOWED_READ_EXTENSIONS,
    DEFAULT_USER_ID,
    DEMO_ORGANIZE_DIR,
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
    render_approval_card,
    render_chat_message,
    render_live_activity_panel,
    render_mode_badge,
)
from ui.styles import inject_premium_css
from utils.helpers import ensure_demo_organize_workspace, ensure_sample_sales_workbook

# Seed safe demo workspace and multi-sheet sample Excel workbook on startup
ensure_demo_organize_workspace(reset=False)
ensure_sample_sales_workbook(force=False)

st.set_page_config(
    page_title="TaskPilot AI — Autonomous AI Agent",
    page_icon="🧭",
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
        st.session_state.nav_page = "AI Agent"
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

# Recover any interrupted QUEUED/RUNNING jobs once on session boot (never auto-approves gated jobs)
if not st.session_state.recovered_on_boot:
    job_manager.recover_interrupted_jobs(run_async=True)
    st.session_state.recovered_on_boot = True

# Restore or initialize active conversation from SQLite
existing_convs = conv_repo.list_conversations(user_id=st.session_state.user_id, limit=40)
if st.session_state.active_conversation_id is None:
    if existing_convs:
        st.session_state.active_conversation_id = existing_convs[0]["conversation_id"]
    else:
        fresh = conv_repo.create_conversation(user_id=st.session_state.user_id, title="New Conversation")
        st.session_state.active_conversation_id = fresh["conversation_id"]
        existing_convs = [fresh]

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


def _process_chat_submission(prompt_text: str, uploaded_path: Path | None = None) -> None:
    cid = st.session_state.active_conversation_id
    with st.spinner("TaskPilot AI is understanding, planning, and executing..."):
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


# ---------------- Left Sidebar ----------------
with st.sidebar:
    st.markdown(
        """
        <div class='tp-brand'>
          <div class='tp-brand-icon'>🧭</div>
          <div>
            <div class='tp-brand-title'>TaskPilot AI</div>
            <div class='tp-brand-sub'>Track 1 • Autopilot Agent</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("➕ New Chat", type="primary", width="stretch"):
        new_conv = conv_repo.create_conversation(
            user_id=st.session_state.user_id,
            title="New Conversation",
        )
        st.session_state.active_conversation_id = new_conv["conversation_id"]
        st.session_state.last_execution = None
        st.session_state.active_job_id = None
        st.session_state.nav_page = "AI Agent"
        st.rerun()

    st.markdown("---")
    pages = [
        "AI Agent",
        "Dashboard",
        "File Analyzer",
        "Execution History",
        "Safety Center",
        "Settings",
        "About Project",
    ]
    selected_page = st.radio(
        "Workspace",
        pages,
        index=pages.index(st.session_state.nav_page) if st.session_state.nav_page in pages else 0,
        label_visibility="collapsed",
    )
    if selected_page != st.session_state.nav_page:
        st.session_state.nav_page = selected_page

    st.markdown("---")
    search_q = st.text_input(
        "Search conversations",
        placeholder="🔍 Search conversations...",
        label_visibility="collapsed",
    )
    st.caption("Recent Conversations")
    convs_to_show = conv_repo.list_conversations(
        user_id=st.session_state.user_id,
        search_query=search_q,
        limit=12,
    )
    for conv_item in convs_to_show:
        cid = conv_item["conversation_id"]
        is_current = cid == st.session_state.active_conversation_id
        prefix = "💬 " if not is_current else "👉 "
        label = f"{prefix}{conv_item['title'][:28]}"
        if st.button(label, key=f"conv_nav_{cid}", width="stretch"):
            st.session_state.active_conversation_id = cid
            st.session_state.nav_page = "AI Agent"
            st.session_state.active_job_id = conv_item.get("last_job_id")
            if conv_item.get("last_job_id"):
                j = job_manager.get_job(conv_item["last_job_id"])
                st.session_state.last_execution = executor._build_result_from_job(j) if j else None
            else:
                st.session_state.last_execution = None
            st.rerun()

    st.markdown(
        f"""
        <div class='tp-user-footer'>
          <strong>User:</strong> <code>{st.session_state.user_id}</code><br>
          <strong>Mode:</strong> {runtime_cfg.active_mode}<br>
          <strong>Tools:</strong> {len(registry.list_tools())} Registered • SQLite
        </div>
        """,
        unsafe_allow_html=True,
    )


nav_page = st.session_state.nav_page


# ---------------- Page 1 (Primary): AI Agent ----------------
if nav_page == "AI Agent":
    active_conv = conv_repo.get_conversation(st.session_state.active_conversation_id)
    if not active_conv:
        active_conv = conv_repo.create_conversation(user_id=st.session_state.user_id)
        st.session_state.active_conversation_id = active_conv["conversation_id"]

    # Header bar
    h_left, h_right = st.columns([3, 1])
    with h_left:
        st.markdown(
            f"<h2 style='margin:0;color:{THEME['text']};'>TaskPilot AI</h2>"
            f"<div style='color:{THEME['muted']};font-size:14px;margin-bottom:6px;'>Autonomous AI Assistant</div>",
            unsafe_allow_html=True,
        )
        render_mode_badge(runtime_cfg)
    with h_right:
        if active_conv.get("attached_file_path"):
            fname = Path(active_conv["attached_file_path"]).name
            st.markdown(
                f"<div style='text-align:right;margin-top:8px;'><span class='tp-file-chip'>📎 Active File: {fname}</span></div>",
                unsafe_allow_html=True,
            )

    if runtime_cfg.active_mode != "Gemini AI Mode":
        st.caption(
            "Running in **Local Deterministic Mode** (no `GEMINI_API_KEY` set). "
            "Intent parsing uses local deterministic rules while all Excel, CSV, report, and file actions run real code."
        )

    messages = conv_repo.list_messages(active_conv["conversation_id"])

    # Determine Live Agent Activity snapshot
    live_job = job_manager.get_job(active_conv["last_job_id"]) if active_conv.get("last_job_id") else None
    if st.session_state.last_execution is not None and (
        not live_job or st.session_state.last_execution.job_id == live_job.get("job_id")
    ):
        activity_snap = build_activity_snapshot(job=live_job, result=st.session_state.last_execution)
    else:
        activity_snap = build_activity_snapshot(job=live_job, result=None)

    chat_col, activity_col = st.columns([2.2, 1.0], gap="large")

    with chat_col:
        if not messages:
            st.markdown(
                f"""
                <div class='tp-welcome-box'>
                  <h3 style='margin:0 0 8px 0;color:{THEME["text"]};'>Hello! I'm TaskPilot AI.</h3>
                  <p style='margin:0;color:{THEME["muted"]};font-size:15px;'>
                    I can help you automate repetitive tasks, analyze Excel files, generate reports and organize files.
                  </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown("**Try an Autopilot task:**")
            suggestions = [
                (
                    "📊 Analyze an Excel spreadsheet.",
                    "Analyze sample_sales.xlsx, calculate total revenue, identify the best-selling product, find missing values and duplicates, create a summary sheet, generate a report and organize the output files.",
                ),
                (
                    "📈 Generate a sales report.",
                    "Analyze sample_sales.csv, calculate total revenue and average sales, and generate a report.",
                ),
                (
                    "🔎 Find missing and duplicate data.",
                    "Analyze sample_sales.xlsx to find missing values and duplicate records.",
                ),
                (
                    "📁 Organize project files.",
                    "Organize files into categories in demo_workspace.",
                ),
                (
                    "📝 Summarize a document.",
                    "Summarize sample_notes.txt and extract key points.",
                ),
                (
                    "🧮 Calculate business metrics.",
                    "Calculate (4350 + 5800 + 2900) / 3 + sqrt(144)",
                ),
            ]
            s_cols_1 = st.columns(3)
            s_cols_2 = st.columns(3)
            for idx, (card_label, card_prompt) in enumerate(suggestions):
                target_col = s_cols_1[idx] if idx < 3 else s_cols_2[idx - 3]
                if target_col.button(card_label, key=f"sug_{idx}", width="stretch"):
                    try:
                        _process_chat_submission(card_prompt)
                        st.rerun()
                    except (ValidationError, SafetyViolationError) as exc:
                        st.error(str(exc))
        else:
            # Scrollable conversation stream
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

            # Show live background job bar if background execution is running
            if live_job and live_job["status"] in {"QUEUED", "RUNNING"}:
                with st.container(border=True):
                    b1, b2 = st.columns([3, 1])
                    b1.progress(
                        min(100, max(0, int(live_job.get("progress_pct", 0)))),
                        text=f"Background Job `{live_job['job_id']}`: Step {live_job['current_step']}/{live_job['total_steps']}",
                    )
                    if b2.button("🔄 Sync Result", width="stretch"):
                        res = executor._build_result_from_job(live_job)
                        conv_engine._record_execution_result_message(active_conv["conversation_id"], res)
                        st.session_state.last_execution = res
                        st.rerun()

        # Quick workspace helper controls above composer
        with st.expander("⚙️ Composer Options & Quick Sample Attachments", expanded=False):
            opt1, opt2, opt3 = st.columns([1.4, 1.4, 1.2])
            sample_pick = opt1.selectbox(
                "Attach workspace sample",
                ["None", "sample_sales.xlsx", "sample_sales.csv", "sample_notes.txt"],
                label_visibility="collapsed",
            )
            if opt2.button("📎 Attach Selected Sample", width="stretch"):
                if sample_pick != "None":
                    sample_p = SAMPLE_DATA_DIR / sample_pick
                    conv_repo.update_conversation(active_conv["conversation_id"], attached_file_path=str(sample_p))
                    st.success(f"Attached `{sample_pick}` to conversation.")
                    st.rerun()
            st.session_state.run_bg_mode = opt3.checkbox(
                "Run in background",
                value=st.session_state.run_bg_mode,
            )

        # Bottom ChatGPT-style Composer with file upload & stop mode
        is_running = bool(live_job and live_job["status"] in {"QUEUED", "RUNNING"})
        chat_payload = st.chat_input(
            "Ask TaskPilot AI to analyze an Excel file, summarize a doc, or organize outputs... (Shift+Enter for newline)",
            key=f"chat_composer_{active_conv['conversation_id']}",
            accept_file=True,
            file_type=["xlsx", "csv", "txt", "md", "json"],
            submit_mode="stop" if is_running else "submit",
        )

        if chat_payload is not None:
            if is_running:
                st.session_state.stop_requested = True
                st.info("Stop signal noted for active background view.")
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
                        st.toast(f"Uploaded `{saved_upload.name}` safely into workspace.")
                    _process_chat_submission(user_text, uploaded_path=saved_upload)
                    st.rerun()
                except (ValidationError, SafetyViolationError) as exc:
                    st.error(f"Safety / Validation Error: {exc}")

    with activity_col:
        render_live_activity_panel(activity_snap)


# ---------------- Page 2: Dashboard ----------------
elif nav_page == "Dashboard":
    st.title("📊 Autopilot Operations Dashboard")
    render_mode_badge(runtime_cfg)
    st.write("")

    metrics = history_repo.get_dashboard_metrics()
    jobs_list = job_manager.list_jobs(limit=15)
    active_jobs_cnt = sum(1 for j in jobs_list if j["status"] in {"QUEUED", "RUNNING", "WAITING_FOR_APPROVAL"})

    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(
        f"<div class='tp-card'><div class='tp-kpi-label'>Total Tasks</div>"
        f"<div class='tp-kpi-value'>{metrics['total_tasks']}</div></div>",
        unsafe_allow_html=True,
    )
    c2.markdown(
        f"<div class='tp-card'><div class='tp-kpi-label'>Completed Tasks</div>"
        f"<div class='tp-kpi-value' style='color:#16A36A;'>{metrics['successful_tasks']}</div></div>",
        unsafe_allow_html=True,
    )
    c3.markdown(
        f"<div class='tp-card'><div class='tp-kpi-label'>Failed Tasks</div>"
        f"<div class='tp-kpi-value' style='color:#DC4545;'>{metrics['failed_tasks']}</div></div>",
        unsafe_allow_html=True,
    )
    c4.markdown(
        f"<div class='tp-card'><div class='tp-kpi-label'>Active / Pending Jobs</div>"
        f"<div class='tp-kpi-value' style='color:#5267E8;'>{active_jobs_cnt} • {metrics['pending_approvals']} Gate(s)</div></div>",
        unsafe_allow_html=True,
    )

    pending_reqs = approval_mgr.list_requests(decision="PENDING")
    if pending_reqs:
        st.subheader(f"Pending Approval Queue ({len(pending_reqs)})")
        for req in pending_reqs[:3]:
            render_approval_card(req, on_approve=_handle_approve, on_reject=_handle_reject, key_prefix="dash")

    st.subheader("Recent Task Executions")
    recent_tasks = history_repo.list_tasks(limit=10)
    if recent_tasks:
        summary_rows = [
            {
                "Task ID": t["task_id"],
                "Request": t["user_request"][:75] + ("..." if len(t["user_request"]) > 75 else ""),
                "Tools": ", ".join(t["tools_selected"]),
                "Status": t["status"],
                "Verification": t["verification_status"] or "-",
                "Updated": t["updated_at"],
            }
            for t in recent_tasks
        ]
        st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)
    else:
        st.info("No tasks executed yet. Start a task in the **AI Agent** chat workspace.")


# ---------------- Page 3: File Analyzer ----------------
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


# ---------------- Page 4: Execution History ----------------
elif nav_page == "Execution History":
    st.title("📜 Execution History, Conversations, Jobs & Memory")
    tab_hist, tab_convs, tab_jobs, tab_mem = st.tabs(
        ["Previous Tasks", "Conversation History", "Background Jobs", "Agent Memory"]
    )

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
                        if details["logs"]:
                            st.markdown("**Execution Logs:**")
                            st.dataframe(pd.DataFrame(details["logs"]), width="stretch")
                        st.markdown("**Final Result:**")
                        st.markdown(details["final_result"] or "_Pending_")

    with tab_convs:
        all_convs = conv_repo.list_conversations(user_id=st.session_state.user_id, limit=40)
        if not all_convs:
            st.info("No conversations saved yet.")
        else:
            for cv in all_convs:
                msgs = conv_repo.list_messages(cv["conversation_id"])
                with st.expander(f"💬 {cv['title']} — `{cv['status']}` ({len(msgs)} message(s) • {cv['updated_at']})"):
                    for m in msgs:
                        st.markdown(f"**{m['role'].upper()}** ({m['created_at']}): {m['content'][:250]}")
                    if st.button("Open in AI Agent", key=f"open_cv_{cv['conversation_id']}"):
                        st.session_state.active_conversation_id = cv["conversation_id"]
                        st.session_state.nav_page = "AI Agent"
                        st.rerun()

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


# ---------------- Page 5: Safety Center ----------------
elif nav_page == "Safety Center":
    st.title("🛡️ Safety & Security Center")
    st.markdown(
        """
        <div class='tp-card'>
          <strong>Active Permissions & Guardrails:</strong>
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
        render_approval_card(req, on_approve=_handle_approve, on_reject=_handle_reject, key_prefix="sc")

    st.subheader("Approval, Rejection & Security Audit Log")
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


# ---------------- Page 6: Settings ----------------
elif nav_page == "Settings":
    st.title("⚙️ Settings & Provider Configuration")
    st.markdown(
        f"**Gemini API Key Status:** {'✅ Configured in environment' if runtime_cfg.has_gemini_key else '⚠️ Not configured (Local Deterministic Mode active)'}"
    )
    st.caption(f"Authorized Workspace Root: `{runtime_cfg.workspace_root}`")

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


# ---------------- Page 7: About Project ----------------
elif nav_page == "About Project":
    st.title("ℹ️ About TaskPilot AI (Track 1: Autopilot)")
    st.markdown(
        """
        **TaskPilot AI** is an autonomous conversational AI agent built for the **"Beyond the Chat Box – AI Agent Hackathon"** by Vlinder (**Track 1 – Autopilot**).

        ### Problem Statement
        Traditional chatbots only generate text advice—leaving users to manually inspect Excel workbooks, calculate revenue metrics, spot missing or duplicate rows, update summary sheets, build reports, and organize deliverables.

        ### Architecture & Technology Stack
        - **Conversation & Planning Layer:** Multi-turn context engine (`agent/conversation.py`) + planner (`agent/planner.py`) supporting Local Deterministic Mode and optional Google Gemini API.
        - **Execution, Recovery & Verification:** 8-stage execution engine (`agent/executor.py`), SQLite background job recovery (`agent/job_manager.py`), and disk verifier (`tools/file_verifier.py`).
        - **8-Tool Registry:** `csv_analyzer`, `excel_analyzer`, `excel_updater`, `text_summarizer`, `file_organizer`, `report_generator`, `calculator`, `file_verifier`.
        - **Safety & Persistence:** Workspace sandboxing, untrusted document protection, human approval gates, and SQLite storage for conversations, tasks, jobs, audit logs, and user-scoped memory.
        """
    )
