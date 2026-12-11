"""Intelligent multi-turn Conversation Engine bridging Chat UI and Autonomous Agent."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from agent.executor import AgentExecutor, ExecutionResult
from agent.job_manager import BackgroundJobManager
from config import DB_PATH, DEFAULT_USER_ID, DEMO_ORGANIZE_DIR, SAMPLE_DATA_DIR, get_gemini_api_key, get_runtime_config
from database.conversations import ConversationRepository
from safety.validator import ValidationError, validate_task_prompt
from tools.csv_analyzer import run_csv_analyzer
from tools.excel_analyzer import run_excel_analyzer
from utils.helpers import to_json_safe

_GREETINGS = {"hi", "hello", "hey", "good morning", "good afternoon", "good evening", "help", "start"}
_PROCEED_WORDS = {"proceed", "yes", "go ahead", "run", "run it", "start", "execute", "ok", "okay", "sure", "do it"}
_USE_SAMPLE_WORDS = {"use sample", "sample", "use sample file", "use sample excel", "use sample_sales.xlsx"}

_ACTION_KEYWORDS = (
    "analyze", "analyse", "calculate", "compute", "summarize", "summary",
    "organize", "categorize", "sort", "report", "update", "workbook",
    "sheet", "missing", "duplicate", "revenue", "sales", "product", "verify",
)


def build_activity_snapshot(
    job: dict[str, Any] | None = None,
    result: ExecutionResult | None = None,
) -> dict[str, Any]:
    """Build the 8-stage Live Agent Activity snapshot from real backend job/result state."""
    stages = [
        {"label": "Understanding request", "status": "Waiting"},
        {"label": "Planning task", "status": "Waiting"},
        {"label": "Selecting tools", "status": "Waiting"},
        {"label": "Checking permissions", "status": "Waiting"},
        {"label": "Executing tools", "status": "Waiting"},
        {"label": "Waiting for approval", "status": "Waiting"},
        {"label": "Verifying results", "status": "Waiting"},
        {"label": "Preparing final response", "status": "Waiting"},
    ]

    if result is not None:
        raw_states = result.stage_states or {}
        map_status = {
            "completed": "Completed",
            "in_progress": "Running",
            "awaiting_approval": "Waiting for approval",
            "failed": "Failed",
            "pending": "Waiting",
        }
        stages[0]["status"] = map_status.get(raw_states.get("Task Understanding", "completed"), "Completed")
        stages[1]["status"] = map_status.get(raw_states.get("Planning", "completed"), "Completed")
        stages[2]["status"] = map_status.get(raw_states.get("Tool Selection", "completed"), "Completed")
        stages[3]["status"] = map_status.get(raw_states.get("Safety Check", "completed"), "Completed")

        exec_state = raw_states.get("Execution", "pending")
        if result.status == "AWAITING_APPROVAL":
            stages[4]["status"] = "Completed" if any(s["status"] == "COMPLETED" for s in result.memory.step_results) else "Running"
            stages[5]["status"] = "Waiting for approval"
            stages[6]["status"] = "Waiting"
            stages[7]["status"] = "Waiting"
        elif result.status == "FAILED":
            stages[4]["status"] = "Failed"
            stages[5]["status"] = "Completed" if result.pending_approval_id is None else "Failed"
            stages[6]["status"] = map_status.get(raw_states.get("Verification", "failed"), "Failed")
            stages[7]["status"] = "Failed"
        elif result.status == "REJECTED":
            stages[4]["status"] = "Completed"
            stages[5]["status"] = "Failed"
            stages[6]["status"] = "Waiting"
            stages[7]["status"] = "Completed"
        else:
            stages[4]["status"] = map_status.get(exec_state, "Completed")
            stages[5]["status"] = "Completed"
            stages[6]["status"] = map_status.get(raw_states.get("Verification", "completed"), "Completed")
            stages[7]["status"] = map_status.get(raw_states.get("Final Result", "completed"), "Completed")

        completed_steps = [s for s in result.memory.step_results if s["status"] == "COMPLETED"]
        done_nums = {s["step_number"] for s in completed_steps}
        pending_steps = [
            {"step_number": s.step_number, "title": s.title, "tool": s.tool_name}
            for s in result.plan.steps
            if s.step_number not in done_nums
        ]
        current_tool = (
            result.memory.step_results[-1]["tool"]
            if result.memory.step_results
            else (result.plan.steps[0].tool_name if result.plan.steps else "-")
        )
        total_ms = sum(int(s.get("duration_ms", 0)) for s in result.memory.step_results)
        return {
            "task_name": result.plan.understood_intent,
            "status": result.status,
            "current_tool": current_tool,
            "duration_ms": total_ms,
            "completed_steps": completed_steps,
            "pending_steps": pending_steps,
            "error_details": result.error_message,
            "stages": stages,
        }

    if job is not None:
        status = job["status"]
        stages[0]["status"] = "Completed"
        stages[1]["status"] = "Completed"
        stages[2]["status"] = "Completed"
        stages[3]["status"] = "Completed"
        if status == "QUEUED":
            stages[4]["status"] = "Waiting"
        elif status == "RUNNING":
            stages[4]["status"] = "Running"
        elif status == "WAITING_FOR_APPROVAL":
            stages[4]["status"] = "Completed"
            stages[5]["status"] = "Waiting for approval"
        elif status == "COMPLETED":
            for st_item in stages:
                st_item["status"] = "Completed"
        elif status == "FAILED":
            stages[4]["status"] = "Failed"
            stages[6]["status"] = "Failed"
            stages[7]["status"] = "Failed"
        elif status == "REJECTED":
            stages[5]["status"] = "Failed"
            stages[7]["status"] = "Completed"

        completed_steps = list(job.get("completed_steps", []))
        done_nums = {s["step_number"] for s in completed_steps if s.get("status") == "COMPLETED"}
        pending_steps = [
            {"step_number": s["step_number"], "title": s["title"], "tool": s["tool_name"]}
            for s in job.get("plan", [])
            if s["step_number"] not in done_nums
        ]
        current_tool = (
            completed_steps[-1]["tool"]
            if completed_steps
            else (pending_steps[0]["tool"] if pending_steps else "-")
        )
        total_ms = sum(int(s.get("duration_ms", 0)) for s in completed_steps)
        return {
            "task_name": job["user_request"],
            "status": status,
            "current_tool": current_tool,
            "duration_ms": total_ms,
            "completed_steps": completed_steps,
            "pending_steps": pending_steps,
            "error_details": job.get("error_message"),
            "stages": stages,
        }

    return {
        "task_name": "Idle — Ready for instructions",
        "status": "IDLE",
        "current_tool": "-",
        "duration_ms": 0,
        "completed_steps": [],
        "pending_steps": [],
        "error_details": None,
        "stages": stages,
    }


class ConversationEngine:
    """Handles natural multi-turn agent conversations, clarification, context merging, and tool execution."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self.convs = ConversationRepository(db_path)
        self.executor = AgentExecutor(db_path=db_path)
        self.jobs = BackgroundJobManager(db_path=db_path)

    def handle_user_turn(
        self,
        conversation_id: str,
        user_text: str = "",
        uploaded_file_path: str | Path | None = None,
        user_id: str = DEFAULT_USER_ID,
        ai_provider: str | None = None,
        max_retries: int = 2,
        run_async: bool = False,
    ) -> dict[str, Any]:
        """Process a user message + optional uploaded file inside a persistent conversation."""
        conv = self.convs.get_conversation(conversation_id)
        if not conv:
            conv = self.convs.create_conversation(user_id=user_id)
            conversation_id = conv["conversation_id"]

        cleaned_text = (user_text or "").strip()
        attachments = [Path(uploaded_file_path).name] if uploaded_file_path else []
        display_user_msg = cleaned_text or (
            f"Uploaded file: `{Path(uploaded_file_path).name}`" if uploaded_file_path else ""
        )
        if not display_user_msg:
            raise ValidationError("Please enter a message or attach a supported file.")

        if cleaned_text:
            validate_task_prompt(cleaned_text)

        # Save user message immediately
        self.convs.add_message(
            conversation_id=conversation_id,
            role="user",
            content=display_user_msg,
            message_type="text",
            attachments=attachments,
        )

        # Auto-name new conversation from first meaningful prompt
        if conv["title"] == "New Conversation" and cleaned_text:
            short_title = cleaned_text[:52] + ("..." if len(cleaned_text) > 52 else "")
            self.convs.update_conversation(conversation_id, title=short_title)

        # Update active attached file if user uploaded a new one
        active_file = str(uploaded_file_path) if uploaded_file_path else conv.get("attached_file_path")
        if uploaded_file_path:
            self.convs.update_conversation(conversation_id, attached_file_path=str(uploaded_file_path))

        cfg = get_runtime_config(preferred_provider=ai_provider, max_retries=max_retries)
        low = cleaned_text.lower().strip(".!? ")

        # 1. Greeting or help inquiry
        if low in _GREETINGS and not uploaded_file_path:
            reply = (
                f"Hello! I'm **NexaFlow AI** (*From Intent to Action.* — running in **{cfg.active_mode}**).\n\n"
                "Tell me what you'd like to automate—for example:\n"
                "- Upload a `.xlsx` or `.csv` file and say **\"Analyze this sales Excel file, create a summary sheet, generate a report and organize the output files\"**\n"
                "- Say **\"Organize files in demo_workspace\"** to preview safe file categorization\n"
                "- Paste or upload a `.txt` document to summarize key points"
            )
            msg = self.convs.add_message(conversation_id, "assistant", reply, message_type="text")
            return {"conversation_id": conversation_id, "assistant_message": msg, "execution_result": None}

        # 2. User uploaded a file with NO task instruction yet (or following a file request)
        pending = conv.get("pending_clarification") or {}
        if uploaded_file_path and (not cleaned_text or low in {"here it is", "here is the file", "uploaded", "attached"}):
            inspect_summary, inspect_meta = self._inspect_uploaded_file(Path(uploaded_file_path))
            prior_instr = (conv.get("combined_instructions") or "").strip()
            self.convs.update_conversation(
                conversation_id,
                status="AWAITING_CLARIFICATION",
                pending_clarification={
                    "awaiting_confirmation": True,
                    "inspected_file": str(uploaded_file_path),
                    "prior_instructions": prior_instr,
                },
            )
            msg = self.convs.add_message(
                conversation_id,
                "assistant",
                inspect_summary,
                message_type="file_inspection",
                metadata=inspect_meta,
            )
            return {"conversation_id": conversation_id, "assistant_message": msg, "execution_result": None}

        # 3. User responded "use sample" to a clarification prompt
        if low in _USE_SAMPLE_WORDS:
            sample_target = SAMPLE_DATA_DIR / ("sample_sales.csv" if "csv" in (conv.get("combined_instructions") or "").lower() else "sample_sales.xlsx")
            active_file = str(sample_target)
            self.convs.update_conversation(conversation_id, attached_file_path=active_file)
            prior_instr = (conv.get("combined_instructions") or "").strip()
            if prior_instr:
                return self._execute_combined_task(
                    conversation_id=conversation_id,
                    combined_prompt=prior_instr,
                    attached_file=active_file,
                    user_id=user_id,
                    ai_provider=cfg.ai_provider,
                    max_retries=max_retries,
                    run_async=run_async,
                )
            inspect_summary, inspect_meta = self._inspect_uploaded_file(sample_target)
            self.convs.update_conversation(
                conversation_id,
                status="AWAITING_CLARIFICATION",
                pending_clarification={"awaiting_confirmation": True, "inspected_file": active_file},
            )
            msg = self.convs.add_message(conversation_id, "assistant", inspect_summary, message_type="file_inspection", metadata=inspect_meta)
            return {"conversation_id": conversation_id, "assistant_message": msg, "execution_result": None}

        # 4. User confirmed to proceed after file inspection or clarification
        if low in _PROCEED_WORDS and (pending.get("awaiting_confirmation") or active_file):
            prior_instr = (conv.get("combined_instructions") or pending.get("prior_instructions") or "").strip()
            if not prior_instr:
                if active_file and Path(active_file).suffix.lower() == ".xlsx":
                    prior_instr = "Analyze this sales Excel file, calculate total revenue, identify the best-selling product, find missing values and duplicates, and generate a report."
                elif active_file and Path(active_file).suffix.lower() == ".csv":
                    prior_instr = "Analyze this CSV dataset, calculate total revenue, identify missing values, find duplicates, and generate a report."
                else:
                    prior_instr = "Summarize this document."
            return self._execute_combined_task(
                conversation_id=conversation_id,
                combined_prompt=prior_instr,
                attached_file=active_file,
                user_id=user_id,
                ai_provider=cfg.ai_provider,
                max_retries=max_retries,
                run_async=run_async,
            )

        # 5. Follow-up question on an already executed task in this conversation
        if conv.get("last_job_id") and self._is_followup_question(cleaned_text):
            answer = self._answer_followup_from_job(
                job_id=conv["last_job_id"],
                question=cleaned_text,
                ai_provider=cfg.ai_provider,
            )
            msg = self.convs.add_message(conversation_id, "assistant", answer, message_type="text")
            return {"conversation_id": conversation_id, "assistant_message": msg, "execution_result": None}

        # 6. Combine incremental instructions when user adds to an ongoing task context
        if self._is_additive_instruction(cleaned_text) and (conv.get("combined_instructions") or active_file):
            base_instr = (conv.get("combined_instructions") or "").strip()
            if not base_instr and active_file:
                base_instr = f"Analyze {Path(active_file).name}"
            combined = f"{base_instr}. {cleaned_text}".strip(". ")
            # If waiting on file inspection, acknowledge and ask or run if file is already present
            if active_file or self._has_explicit_target_or_builtin(combined):
                return self._execute_combined_task(
                    conversation_id=conversation_id,
                    combined_prompt=combined,
                    attached_file=active_file,
                    user_id=user_id,
                    ai_provider=cfg.ai_provider,
                    max_retries=max_retries,
                    run_async=run_async,
                )

        # 7. Detect ambiguity / missing file before guessing!
        clarification = self._check_needs_clarification(cleaned_text, active_file)
        if clarification is not None:
            self.convs.update_conversation(
                conversation_id,
                status="AWAITING_CLARIFICATION",
                combined_instructions=cleaned_text,
                pending_clarification=clarification["state"],
            )
            msg = self.convs.add_message(
                conversation_id,
                "assistant",
                clarification["reply"],
                message_type="clarification",
            )
            return {"conversation_id": conversation_id, "assistant_message": msg, "execution_result": None}

        # 8. Direct task execution (single-turn or with attached file)
        return self._execute_combined_task(
            conversation_id=conversation_id,
            combined_prompt=cleaned_text,
            attached_file=active_file,
            user_id=user_id,
            ai_provider=cfg.ai_provider,
            max_retries=max_retries,
            run_async=run_async,
        )

    def handle_approval_in_conversation(
        self,
        conversation_id: str,
        approval_id: str,
        approved: bool,
        reason: str = "",
    ) -> dict[str, Any]:
        """Resolve a human approval inside a conversation and append the resulting assistant message."""
        outcome = self.executor.resolve_approval(
            approval_id=approval_id,
            approved=approved,
            reason=reason or ("Approved in chat workspace" if approved else "Rejected in chat workspace"),
        )

        if not approved:
            cancel_msg = (
                f"Operation `{approval_id}` was **cancelled** as requested. "
                "No files were created or modified."
            )
            self.convs.update_conversation(conversation_id, status="ACTIVE")
            msg = self.convs.add_message(
                conversation_id,
                "assistant",
                cancel_msg,
                message_type="text",
                metadata={"approval_id": approval_id, "decision": "REJECTED"},
            )
            return {"outcome": outcome, "assistant_message": msg, "execution_result": None}

        resumed: ExecutionResult | None = outcome.get("resumed_result")
        if resumed is not None:
            msg = self._record_execution_result_message(conversation_id, resumed)
            return {"outcome": outcome, "assistant_message": msg, "execution_result": resumed}

        msg = self.convs.add_message(
            conversation_id,
            "assistant",
            outcome["summary"],
            message_type="execution_result",
        )
        self.convs.update_conversation(conversation_id, status="COMPLETED")
        return {"outcome": outcome, "assistant_message": msg, "execution_result": None}

    def _execute_combined_task(
        self,
        conversation_id: str,
        combined_prompt: str,
        attached_file: str | None,
        user_id: str,
        ai_provider: str,
        max_retries: int,
        run_async: bool,
    ) -> dict[str, Any]:
        self.convs.update_conversation(
            conversation_id,
            combined_instructions=combined_prompt,
            pending_clarification={},
            status="RUNNING",
        )

        if run_async:
            job, is_dup = self.jobs.submit_job(
                user_request=combined_prompt,
                attached_file_path=attached_file,
                ai_provider=ai_provider,
                max_retries=max_retries,
                user_id=user_id,
                run_async=True,
            )
            self.convs.update_conversation(
                conversation_id,
                last_job_id=job["job_id"],
                last_task_id=job["task_id"],
                status="RUNNING",
            )
            msg = self.convs.add_message(
                conversation_id,
                "assistant",
                f"Started background job `{job['job_id']}` for: *{combined_prompt}*",
                message_type="text",
                metadata={"job_id": job["job_id"], "task_id": job["task_id"]},
            )
            return {"conversation_id": conversation_id, "assistant_message": msg, "execution_result": None, "job": job}

        result = self.executor.run_task(
            user_request=combined_prompt,
            attached_file_path=attached_file,
            ai_provider=ai_provider,
            max_retries=max_retries,
            user_id=user_id,
        )
        msg = self._record_execution_result_message(conversation_id, result)
        return {"conversation_id": conversation_id, "assistant_message": msg, "execution_result": result}

    def _record_execution_result_message(
        self,
        conversation_id: str,
        result: ExecutionResult,
    ) -> dict[str, Any]:
        conv_status = "AWAITING_APPROVAL" if result.status == "AWAITING_APPROVAL" else result.status
        self.convs.update_conversation(
            conversation_id,
            status=conv_status,
            last_job_id=result.job_id,
            last_task_id=result.task_id,
        )

        if result.status == "AWAITING_APPROVAL" and result.pending_approval_id:
            msg_type = "approval_request"
            content = (
                f"I've completed the read-only analysis and prepared the proposed modification "
                f"(`{result.pending_approval_id}`). Please review the details below and **Approve** or **Reject**."
            )
        elif result.status == "FAILED":
            msg_type = "error"
            content = result.final_response
        else:
            msg_type = "execution_result"
            content = result.final_response

        meta = to_json_safe(
            {
                "task_id": result.task_id,
                "job_id": result.job_id,
                "status": result.status,
                "mode": result.mode,
                "approval_id": result.pending_approval_id,
                "verification_status": result.verification.status,
                "tools_selected": result.plan.tools_selected,
                "artifacts": result.memory.artifacts,
                "charts": result.memory.charts,
                "proof_of_value": result.proof_of_value,
                "execution_duration_ms": result.execution_duration_ms,
                "security_warnings": result.memory.security_warnings,
            }
        )
        return self.convs.add_message(
            conversation_id,
            "assistant",
            content,
            message_type=msg_type,
            metadata=meta,
        )

    @staticmethod
    def _inspect_uploaded_file(path: Path) -> tuple[str, dict[str, Any]]:
        ext = path.suffix.lower()
        if ext == ".xlsx":
            res = run_excel_analyzer(file_path=path)
            d = res["data"]
            sheets = ", ".join(f"`{s}`" for s in d.get("worksheet_names", []))
            msg = (
                f"I inspected **`{path.name}`** and found **{d['worksheet_count']} worksheet(s)** "
                f"({sheets}) with **{d['row_count']} rows** in `{d['primary_worksheet']}`.\n\n"
                "I can:\n"
                "- Calculate total revenue, averages, and top-selling products\n"
                "- Detect missing values and duplicate records\n"
                "- Create a formatted `Summary` worksheet (with your approval)\n"
                "- Generate downloadable HTML/Markdown reports & organize outputs\n\n"
                "Reply **'proceed'** to run the analysis, or tell me specific steps like *'Also generate a summary sheet'*."
            )
            return msg, {"inspected_file": str(path), "worksheet_names": d.get("worksheet_names", [])}

        if ext == ".csv":
            res = run_csv_analyzer(file_path=path)
            d = res["data"]
            msg = (
                f"I inspected **`{path.name}`** ({d['row_count']} rows × {d['column_count']} columns). "
                "Reply **'proceed'** to calculate revenue, missing values, duplicates, and generate a report, "
                "or tell me what specific analysis you want."
            )
            return msg, {"inspected_file": str(path)}

        msg = (
            f"Uploaded **`{path.name}`**. Reply **'proceed'** to summarize its key points, "
            "or tell me what you'd like me to do with it."
        )
        return msg, {"inspected_file": str(path)}

    @staticmethod
    def _check_needs_clarification(text: str, active_file: str | None) -> dict[str, Any] | None:
        low = text.lower().strip()
        has_action = any(kw in low for kw in _ACTION_KEYWORDS) or bool(re.search(r"[+\-*/%^]", low))

        # Case 1: User asks to analyze their personal Excel/CSV/document without attaching a file
        mentions_personal_file = bool(
            re.search(r"\b(?:my|uploaded|this)\s+(?:sales\s+)?(?:excel|workbook|spreadsheet|csv|file|document)\b", low)
        )
        mentions_explicit_sample = (
            "sample" in low
            or "sample_sales" in low
            or "sample_notes" in low
            or "demo_workspace" in low
            or bool(re.search(r"\b[A-Za-z0-9_\-]+\.(?:xlsx|csv|txt|md)\b", text))
        )
        is_full_autopilot_demo_phrase = (
            "total revenue" in low and ("summary sheet" in low or "generate a report" in low)
        )

        if (
            mentions_personal_file
            and not active_file
            and not mentions_explicit_sample
            and not is_full_autopilot_demo_phrase
            and "organize" not in low
        ):
            return {
                "reply": (
                    "Sure! Please upload your file (`.xlsx`, `.csv`, or `.txt`) using the attachment icon in the composer below, "
                    "or reply **'use sample'** to run on the built-in `sample_sales.xlsx` workbook."
                ),
                "state": {"awaiting_file": True, "prior_instructions": text},
            }

        # Case 2: Very vague request with no clear tool intent and no file
        if not has_action and not active_file and len(low.split()) <= 6:
            return {
                "reply": (
                    "Could you clarify what task you'd like me to automate? For example:\n"
                    "- **Excel/CSV Analysis:** *\"Analyze sample_sales.xlsx, find missing/duplicate rows, and add a summary sheet\"*\n"
                    "- **File Organization:** *\"Organize files in demo_workspace\"*\n"
                    "- **Document Summary:** *\"Summarize sample_notes.txt\"*\n"
                    "- **Calculation:** *\"Calculate (4350 + 5800) / 2\"*"
                ),
                "state": {"awaiting_clarification": True, "prior_instructions": text},
            }

        return None

    @staticmethod
    def _is_additive_instruction(text: str) -> bool:
        low = text.lower().strip()
        return low.startswith(("also ", "and ", "plus ", "include ", "add "))

    @staticmethod
    def _has_explicit_target_or_builtin(text: str) -> bool:
        low = text.lower()
        return any(
            k in low
            for k in ("sample", "demo_workspace", ".xlsx", ".csv", ".txt", ".md", "organize", "calculate")
        )

    @staticmethod
    def _is_followup_question(text: str) -> bool:
        low = text.lower().strip()
        if ConversationEngine._is_additive_instruction(low):
            return False
        # Do not treat a new task command as a Q&A follow-up
        new_command_verbs = ("update ", "organize ", "summarize ", "calculate ", "generate ", "create ", "analyze ")
        if low.startswith(new_command_verbs):
            return False
        return low.endswith("?") or low.startswith(("what ", "which ", "how many ", "how much ", "why ", "explain ", "show "))

    def _answer_followup_from_job(
        self,
        job_id: str,
        question: str,
        ai_provider: str,
    ) -> str:
        job = self.jobs.get_job(job_id)
        if not job:
            return "I couldn't find the previous task details in SQLite. Please run a task first."

        snap = job.get("memory_snapshot", {})
        tool_outputs = snap.get("tool_outputs", {})
        tabular = tool_outputs.get("excel_analyzer") or tool_outputs.get("csv_analyzer")

        cfg = get_runtime_config(preferred_provider=ai_provider)
        if cfg.ai_provider == "gemini" and cfg.has_gemini_key and tool_outputs:
            try:
                from google import genai  # type: ignore

                client = genai.Client(api_key=get_gemini_api_key())
                resp = client.models.generate_content(
                    model=cfg.gemini_model,
                    contents=(
                        "Answer the user's question strictly from the verified JSON tool output below. "
                        "Do not invent any numbers or facts.\n\n"
                        f"Question: {question}\n\nVerified Tool Output:\n{to_json_safe(tool_outputs)}"
                    ),
                )
                if resp and getattr(resp, "text", None):
                    return resp.text.strip()
            except Exception:
                pass

        # Deterministic grounded follow-up answer
        low = question.lower()
        if tabular:
            metrics = tabular.get("sales_metrics", {})
            if "missing" in low:
                by_col = tabular.get("missing_by_column", {})
                return (
                    f"In `{tabular.get('file_name')}`, I detected **{tabular.get('total_missing_values', 0)}** missing value(s) "
                    f"across **{tabular.get('rows_with_missing', 0)}** row(s): `{by_col}`."
                )
            if "duplicate" in low:
                return (
                    f"I detected **{tabular.get('duplicate_count', 0)}** duplicate record(s) in `{tabular.get('file_name')}`."
                )
            if "top" in low or "best" in low or "product" in low:
                top = metrics.get("top_selling_product", {})
                if top:
                    return (
                        f"The top-selling product is **{top.get('product')}** with **${top.get('revenue', 0):,.2f}** in revenue "
                        f"({top.get('units', 'N/A')} units across {top.get('transactions', 0)} transactions)."
                    )
            if "revenue" in low or "total" in low or "average" in low:
                return (
                    f"Total revenue is **${metrics.get('total_revenue', 0):,.2f}**, average sale is **${metrics.get('average_sales', 0):,.2f}**, "
                    f"min sale is **${metrics.get('min_single_sale', 0):,.2f}**, and max sale is **${metrics.get('max_single_sale', 0):,.2f}**."
                )
            if "sheet" in low or "worksheet" in low:
                return (
                    f"Workbook `{tabular.get('file_name')}` contains **{tabular.get('worksheet_count', 1)}** worksheet(s): "
                    f"{', '.join(tabular.get('worksheet_names', []))}."
                )

        return (
            f"Based on the latest task (`{job['task_id']}`, status `{job['status']}`), here is what was completed:\n"
            + "\n".join(f"- **{s['tool']}**: {s['summary']}" for s in job.get("completed_steps", []))
        )
