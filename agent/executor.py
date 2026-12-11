"""Autonomous Agent Execution Engine with checkpoints, retries, safety gates, and SQLite persistence."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agent.memory import AgentMemory
from agent.planner import ExecutionPlan, PlanStep, TaskPlanner
from agent.verifier import ResultVerifier, VerificationResult
from config import (
    DB_PATH,
    DEFAULT_MAX_RETRIES,
    DEFAULT_USER_ID,
    OUTPUTS_DIR,
    REPORTS_DIR,
    WORKBOOKS_DIR,
    get_runtime_config,
)
from database.history import HistoryRepository
from database.jobs import JobRepository
from database.memory_store import PersistentMemoryStore
from safety.approval import ApprovalManager
from safety.permissions import SafetyViolationError, check_operation_permitted
from safety.validator import ValidationError, validate_task_prompt
from tools.excel_updater import execute_approved_workbook_update
from tools.file_organizer import execute_approved_moves
from tools.registry import ToolRegistry
from utils.helpers import generate_id, to_json_safe, utc_now_iso
from utils.logger import get_logger, redact_secrets

logger = get_logger("taskpilot.executor")


@dataclass
class ExecutionResult:
    """Complete result bundle returned after running or resuming an autonomous task."""

    task_id: str
    user_request: str
    status: str  # COMPLETED | FAILED | AWAITING_APPROVAL | REJECTED
    mode: str
    plan: ExecutionPlan
    memory: AgentMemory
    verification: VerificationResult
    final_response: str
    job_id: str | None = None
    pending_approval_id: str | None = None
    pending_approval_details: dict[str, Any] | None = None
    error_message: str | None = None
    stage_states: dict[str, str] = field(default_factory=dict)
    proof_of_value: dict[str, Any] = field(default_factory=dict)
    execution_duration_ms: int = 0
    duplicate_prevented: bool = False


class AgentExecutor:
    """Runs and resumes the full 8-stage autonomous agent workflow."""

    def __init__(
        self,
        db_path: Path = DB_PATH,
        registry: ToolRegistry | None = None,
        max_retries: int = DEFAULT_MAX_RETRIES,
    ) -> None:
        self.db_path = db_path
        self.registry = registry or ToolRegistry()
        self.planner = TaskPlanner(self.registry)
        self.verifier = ResultVerifier()
        self.history = HistoryRepository(db_path)
        self.jobs = JobRepository(db_path)
        self.approvals = ApprovalManager(db_path)
        self.memory_store = PersistentMemoryStore(db_path)
        self.max_retries = max_retries

    def prepare_job(
        self,
        user_request: str,
        attached_file_path: str | Path | None = None,
        target_directory: str | Path | None = None,
        ai_provider: str | None = None,
        max_retries: int | None = None,
        user_id: str = DEFAULT_USER_ID,
        idempotency_key: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        """Validate, plan, and register a persistent job. Returns (job_record, is_duplicate)."""
        if idempotency_key:
            existing = self.jobs.find_active_or_recent_by_key(idempotency_key)
            if existing:
                return existing, True

        retries_allowed = self.max_retries if max_retries is None else max(0, max_retries)
        cfg = get_runtime_config(preferred_provider=ai_provider, max_retries=retries_allowed)
        cleaned_prompt = validate_task_prompt(user_request)

        plan = self.planner.create_plan(
            user_request=cleaned_prompt,
            attached_file_path=attached_file_path,
            target_directory=target_directory,
            ai_provider=cfg.ai_provider,
        )

        for step in plan.steps:
            if not self.registry.has(step.tool_name):
                raise SafetyViolationError(f"Unregistered tool selected: {step.tool_name}")

        task_id = generate_id("task")
        job_id = generate_id("job")

        self.history.create_task(
            task_id=task_id,
            user_request=cleaned_prompt,
            mode=plan.planner_mode,
            understood_intent=plan.understood_intent,
            execution_plan=plan.to_dict_list(),
            tools_selected=plan.tools_selected,
            status="RUNNING",
        )

        memory = AgentMemory(task_id=task_id, user_request=cleaned_prompt)
        # If the plan organizes generated run outputs, isolate this run's artifacts in outputs/run_<task_id>
        has_run_organizer = any(
            s.tool_name == "file_organizer" and s.arguments.get("organize_run_outputs")
            for s in plan.steps
        )
        if has_run_organizer:
            run_dir = OUTPUTS_DIR / f"run_{task_id}"
            run_dir.mkdir(parents=True, exist_ok=True)
            memory.run_output_dir = str(run_dir)

        memory.set_stage("User Input", "completed")
        memory.log("User Input", "INFO", f"Accepted task prompt ({len(cleaned_prompt)} chars).")
        memory.set_stage("Task Understanding", "completed")
        memory.log("Task Understanding", "INFO", f"Intent: {plan.understood_intent}")
        memory.set_stage("Planning", "completed")
        memory.log("Planning", "INFO", f"Generated {len(plan.steps)}-step plan using {plan.planner_mode}.")
        if plan.fallback_reason:
            memory.log("Planning", "WARNING", plan.fallback_reason)
        memory.set_stage("Tool Selection", "completed")
        memory.log("Tool Selection", "INFO", f"Selected tools: {', '.join(plan.tools_selected)}")

        for lg in memory.logs:
            self.history.add_log(task_id, lg["stage"], lg["level"], lg["message"])

        job = self.jobs.create_job(
            job_id=job_id,
            task_id=task_id,
            idempotency_key=idempotency_key,
            user_request=cleaned_prompt,
            mode=plan.planner_mode,
            plan=plan.to_dict_list(),
            attached_file_path=str(attached_file_path) if attached_file_path else None,
            target_directory=str(target_directory) if target_directory else None,
            ai_provider=cfg.ai_provider,
            max_retries=retries_allowed,
            user_id=user_id,
        )
        # Save initial memory snapshot
        self.jobs.update_progress(
            job_id=job_id,
            status="QUEUED",
            current_step=0,
            total_steps=len(plan.steps),
            completed_steps=[],
            memory_snapshot=memory.to_snapshot(),
            executed_actions=[],
        )
        return self.jobs.get_job(job_id) or job, False

    def run_task(
        self,
        user_request: str,
        attached_file_path: str | Path | None = None,
        target_directory: str | Path | None = None,
        ai_provider: str | None = None,
        max_retries: int | None = None,
        user_id: str = DEFAULT_USER_ID,
        idempotency_key: str | None = None,
    ) -> ExecutionResult:
        """Execute a natural-language task synchronously through all 8 stages."""
        job, is_dup = self.prepare_job(
            user_request=user_request,
            attached_file_path=attached_file_path,
            target_directory=target_directory,
            ai_provider=ai_provider,
            max_retries=max_retries,
            user_id=user_id,
            idempotency_key=idempotency_key,
        )
        if is_dup:
            return self._build_result_from_job(job, duplicate_prevented=True)
        return self.execute_job(job["job_id"])

    def execute_job(self, job_id: str) -> ExecutionResult:
        """Run or resume a checkpointed job from its next unexecuted step."""
        job = self.jobs.get_job(job_id)
        if not job:
            raise KeyError(f"Job '{job_id}' not found.")

        # Never re-run already completed or approval-gated jobs without approval resolution
        if job["status"] == "COMPLETED":
            return self._build_result_from_job(job, duplicate_prevented=True)
        if job["status"] == "WAITING_FOR_APPROVAL":
            return self._build_result_from_job(job, duplicate_prevented=False)

        task_id = job["task_id"]
        steps = [PlanStep.from_dict(s) for s in job["plan"]]
        plan = ExecutionPlan(
            understood_intent=job["user_request"],
            planner_mode=job["mode"],
            steps=steps,
            tools_selected=list(dict.fromkeys(s.tool_name for s in steps)),
        )
        # Restore intent from task record if available
        task_detail = self.history.get_task_details(task_id)
        if task_detail and task_detail.get("understood_intent"):
            plan.understood_intent = task_detail["understood_intent"]

        memory = AgentMemory.from_snapshot(job["memory_snapshot"])
        executed_actions: list[str] = list(job["executed_actions"])
        retries_allowed = int(job.get("max_retries", self.max_retries))
        ai_provider = job.get("ai_provider") or "auto"
        user_id = job.get("user_id") or DEFAULT_USER_ID

        wall_start = time.perf_counter()

        # Stage 5: Safety Check
        memory.set_stage("Safety Check", "in_progress")
        try:
            check_operation_permitted("tool_execution")
            memory.set_stage("Safety Check", "completed")
            msg = "All selected tools passed registry, workspace, and input validation checks."
            memory.log("Safety Check", "INFO", msg)
            self.history.add_log(task_id, "Safety Check", "INFO", msg)
        except SafetyViolationError as exc:
            err = redact_secrets(str(exc))
            memory.set_stage("Safety Check", "failed")
            memory.log("Safety Check", "ERROR", err)
            self.history.add_log(task_id, "Safety Check", "ERROR", err)
            self.history.update_task_completion(task_id, "FAILED", "FAILED", err, err)
            self.jobs.update_progress(
                job_id=job_id,
                status="FAILED",
                current_step=len(memory.step_results),
                total_steps=len(plan.steps),
                completed_steps=memory.step_results,
                memory_snapshot=memory.to_snapshot(),
                executed_actions=executed_actions,
                error_message=err,
                completed_at=utc_now_iso(),
            )
            verification = VerificationResult(passed=False, status="FAILED", summary=err)
            return ExecutionResult(
                task_id=task_id,
                job_id=job_id,
                user_request=job["user_request"],
                status="FAILED",
                mode=plan.planner_mode,
                plan=plan,
                memory=memory,
                verification=verification,
                final_response=f"Blocked by Safety Check: {err}",
                error_message=err,
                stage_states=dict(memory.stage_states),
            )

        # Stage 6: Sequential Execution with Checkpointing & Retry Mechanism
        self.jobs.update_progress(
            job_id=job_id,
            status="RUNNING",
            current_step=len(memory.step_results),
            total_steps=len(plan.steps),
            completed_steps=memory.step_results,
            memory_snapshot=memory.to_snapshot(),
            executed_actions=executed_actions,
            started_at=utc_now_iso(),
        )
        memory.set_stage("Execution", "in_progress")

        pending_approval_id: str | None = None
        pending_approval_details: dict[str, Any] | None = None
        execution_failed = False
        top_error: str | None = None

        for step in plan.steps:
            action_key = f"step_{step.step_number}_{step.tool_name}"
            if action_key in executed_actions:
                # Skip already completed steps on job recovery/resume to prevent duplicate file ops
                continue

            tool = self.registry.get(step.tool_name)
            step_args = self._build_step_arguments(
                step=step,
                task_id=task_id,
                user_request=job["user_request"],
                mode=plan.planner_mode,
                ai_provider=ai_provider,
                memory=memory,
            )

            attempts = 0
            step_output: dict[str, Any] | None = None
            step_error: str | None = None
            start_time = time.perf_counter()

            while attempts <= retries_allowed:
                attempts += 1
                try:
                    logger.info(
                        "Job %s / Task %s step %d executing tool '%s' (attempt %d)",
                        job_id, task_id, step.step_number, step.tool_name, attempts,
                    )
                    step_output = tool.handler(**step_args)
                    step_error = None
                    break
                except (SafetyViolationError, ValidationError, FileNotFoundError) as non_retryable:
                    step_error = redact_secrets(str(non_retryable))
                    break
                except Exception as exc:
                    step_error = redact_secrets(f"{type(exc).__name__}: {exc}")
                    memory.log(
                        "Execution",
                        "WARNING",
                        f"Step {step.step_number} ({step.tool_name}) attempt {attempts} failed: {step_error}",
                    )

            duration_ms = int((time.perf_counter() - start_time) * 1000)

            if step_error is not None or step_output is None:
                execution_failed = True
                top_error = step_error or "Unknown tool execution error."
                step_record = {
                    "step_number": step.step_number,
                    "title": step.title,
                    "tool": step.tool_name,
                    "status": "FAILED",
                    "attempts": attempts,
                    "summary": top_error,
                    "duration_ms": duration_ms,
                }
                memory.step_results.append(step_record)
                self.history.add_step_record(
                    task_id=task_id,
                    step_number=step.step_number,
                    step_title=step.title,
                    tool_name=step.tool_name,
                    status="FAILED",
                    attempts=attempts,
                    output_summary=top_error,
                    duration_ms=duration_ms,
                    error_message=top_error,
                )
                self.history.add_log(task_id, "Execution", "ERROR", f"Step {step.step_number} failed: {top_error}")
                break

            # Handle human approval gate (excel_updater or file_organizer)
            if step_output.get("status") == "pending_approval":
                memory.store_tool_result(step.tool_name, step_output)
                data = step_output.get("data", {})
                if step.tool_name == "excel_updater":
                    action_type = "excel_workbook_update"
                    target_path = str(data.get("target_output_file", ""))
                    proposed_changes = data
                else:
                    action_type = "file_organizer_move"
                    target_path = str(data.get("directory", ""))
                    proposed_changes = data.get("proposed_moves", [])

                pending_approval_id = self.approvals.create_request(
                    task_id=task_id,
                    action_type=action_type,
                    target_path=target_path,
                    proposed_changes=proposed_changes,
                )
                pending_approval_details = self.approvals.get_request(pending_approval_id)

                step_record = {
                    "step_number": step.step_number,
                    "title": step.title,
                    "tool": step.tool_name,
                    "status": "AWAITING_APPROVAL",
                    "attempts": attempts,
                    "summary": step_output.get("summary", "Awaiting human approval"),
                    "duration_ms": duration_ms,
                }
                memory.step_results.append(step_record)
                self.history.add_step_record(
                    task_id=task_id,
                    step_number=step.step_number,
                    step_title=step.title,
                    tool_name=step.tool_name,
                    status="AWAITING_APPROVAL",
                    attempts=attempts,
                    output_summary=step_record["summary"],
                    duration_ms=duration_ms,
                )
                self.history.add_log(
                    task_id,
                    "Safety Check",
                    "WARNING",
                    f"Approval request {pending_approval_id} ({action_type}) staged.",
                )
                break

            # Normal step completion
            memory.store_tool_result(step.tool_name, step_output)
            executed_actions.append(action_key)
            step_record = {
                "step_number": step.step_number,
                "title": step.title,
                "tool": step.tool_name,
                "status": "COMPLETED",
                "attempts": attempts,
                "summary": step_output.get("summary", "Completed"),
                "duration_ms": duration_ms,
            }
            memory.step_results.append(step_record)
            self.history.add_step_record(
                task_id=task_id,
                step_number=step.step_number,
                step_title=step.title,
                tool_name=step.tool_name,
                status="COMPLETED",
                attempts=attempts,
                output_summary=step_record["summary"],
                duration_ms=duration_ms,
            )
            self.history.add_log(
                task_id,
                "Execution",
                "INFO",
                f"Step {step.step_number} ({step.tool_name}) succeeded in {duration_ms}ms.",
            )
            # Checkpoint progress after every step
            self.jobs.update_progress(
                job_id=job_id,
                status="RUNNING",
                current_step=len(executed_actions),
                total_steps=len(plan.steps),
                completed_steps=memory.step_results,
                memory_snapshot=memory.to_snapshot(),
                executed_actions=executed_actions,
            )

        awaiting = pending_approval_id is not None
        if execution_failed:
            memory.set_stage("Execution", "failed")
        elif awaiting:
            memory.set_stage("Execution", "awaiting_approval")
        else:
            memory.set_stage("Execution", "completed")

        # Stage 7: Verification
        verification = self.verifier.verify(plan=plan, memory=memory, awaiting_approval=awaiting)
        if verification.status == "PASSED":
            memory.set_stage("Verification", "completed")
        elif verification.status == "AWAITING_APPROVAL":
            memory.set_stage("Verification", "pending")
        else:
            memory.set_stage("Verification", "failed")
        self.history.add_log(task_id, "Verification", "INFO", verification.summary)

        total_duration_ms = int((time.perf_counter() - wall_start) * 1000)
        proof = self._compute_proof_of_value(plan, memory, total_duration_ms)

        # Stage 8: Final Result & Persistence
        if execution_failed:
            final_status = "FAILED"
            job_status = "FAILED"
            memory.set_stage("Final Result", "failed")
            final_response = f"Task execution failed: {top_error}"
            completed_at = utc_now_iso()
        elif awaiting:
            final_status = "AWAITING_APPROVAL"
            job_status = "WAITING_FOR_APPROVAL"
            memory.set_stage("Final Result", "pending")
            final_response = (
                f"Safety Approval Required (`{pending_approval_id}`): "
                f"{memory.step_results[-1]['summary']} Review proposed changes and approve or reject."
            )
            completed_at = None
        else:
            final_status = "COMPLETED"
            job_status = "COMPLETED"
            memory.set_stage("Final Result", "completed")
            final_response = self._compose_final_response(plan, memory, verification, proof)
            completed_at = utc_now_iso()

        self.history.update_task_completion(
            task_id=task_id,
            status=final_status,
            verification_status=verification.status,
            final_result=final_response,
            error_message=top_error,
        )
        self.jobs.update_progress(
            job_id=job_id,
            status=job_status,
            current_step=len(executed_actions),
            total_steps=len(plan.steps),
            completed_steps=memory.step_results,
            memory_snapshot=memory.to_snapshot(),
            executed_actions=executed_actions,
            pending_approval_id=pending_approval_id,
            error_message=top_error,
            completed_at=completed_at,
        )

        if final_status in {"COMPLETED", "FAILED"}:
            self.memory_store.record_task_outcome(
                task_id=task_id,
                user_request=job["user_request"],
                tools_used=plan.tools_selected,
                status=final_status,
                summary=final_response,
                user_id=user_id,
            )

        return ExecutionResult(
            task_id=task_id,
            job_id=job_id,
            user_request=job["user_request"],
            status=final_status,
            mode=plan.planner_mode,
            plan=plan,
            memory=memory,
            verification=verification,
            final_response=final_response,
            pending_approval_id=pending_approval_id,
            pending_approval_details=pending_approval_details,
            error_message=top_error,
            stage_states=dict(memory.stage_states),
            proof_of_value=proof,
            execution_duration_ms=total_duration_ms,
        )

    def resolve_approval(
        self,
        approval_id: str,
        approved: bool,
        reason: str = "",
        resume_remaining: bool = True,
    ) -> dict[str, Any]:
        """Approve or reject a staged action, execute ONCE if approved, and resume remaining job steps."""
        req = self.approvals.get_request(approval_id)
        if not req:
            raise KeyError(f"Approval ID '{approval_id}' does not exist.")
        if req["decision"] != "PENDING":
            raise ValidationError(f"Approval '{approval_id}' already decided ({req['decision']}).")

        self.approvals.record_decision(approval_id, approved=approved, reason=reason)
        task_id = req.get("task_id")
        linked_job = self.jobs.get_job_by_approval(approval_id)

        if not approved:
            msg = f"Action `{approval_id}` rejected by user. No files were modified."
            if task_id:
                self.history.add_log(task_id, "Safety Check", "WARNING", msg)
                self.history.update_task_completion(
                    task_id=task_id,
                    status="REJECTED",
                    verification_status="PASSED",
                    final_result=msg,
                )
            if linked_job:
                mem = AgentMemory.from_snapshot(linked_job["memory_snapshot"])
                mem.set_stage("Safety Check", "failed")
                mem.set_stage("Final Result", "failed")
                mem.log("Safety Check", "WARNING", msg)
                self.jobs.update_progress(
                    job_id=linked_job["job_id"],
                    status="REJECTED",
                    current_step=linked_job["current_step"],
                    total_steps=linked_job["total_steps"],
                    completed_steps=mem.step_results,
                    memory_snapshot=mem.to_snapshot(),
                    executed_actions=linked_job["executed_actions"],
                    pending_approval_id=None,
                    completed_at=utc_now_iso(),
                )
                self.memory_store.record_task_outcome(
                    task_id=linked_job["task_id"],
                    user_request=linked_job["user_request"],
                    tools_used=[s["tool_name"] for s in linked_job["plan"]],
                    status="REJECTED",
                    summary=msg,
                    user_id=linked_job.get("user_id", DEFAULT_USER_ID),
                )
            return {"status": "rejected", "summary": msg, "approval_id": approval_id}

        # Execute the approved mutating action ONCE
        action_type = req["action_type"]
        if action_type == "excel_workbook_update":
            details = req["proposed_changes"]
            exec_res = execute_approved_workbook_update(
                source_file=details["source_file"],
                target_output_file=details["target_output_file"],
                summary_rows_raw=details["summary_rows_raw"],
                approved=True,
            )
        else:
            exec_res = execute_approved_moves(
                directory_path=req["target_path"],
                proposed_moves=req["proposed_changes"],
                approved=True,
            )

        self.approvals.mark_executed(approval_id, execution_note=exec_res["summary"])
        if task_id:
            self.history.add_log(task_id, "Execution", "INFO", exec_res["summary"])

        # Update linked job snapshot & resume remaining steps if any
        if linked_job:
            mem = AgentMemory.from_snapshot(linked_job["memory_snapshot"])
            executed_actions = list(linked_job["executed_actions"])

            # Find the step awaiting approval
            tool_name = "excel_updater" if action_type == "excel_workbook_update" else "file_organizer"
            for step_info in linked_job["plan"]:
                action_key = f"step_{step_info['step_number']}_{step_info['tool_name']}"
                if step_info["tool_name"] == tool_name and action_key not in executed_actions:
                    executed_actions.append(action_key)
                    break

            mem.store_tool_result(tool_name, exec_res)
            if tool_name == "file_organizer":
                moved_files = exec_res.get("data", {}).get("moved_files", [])
                mem.update_artifact_paths(moved_files)

            # Update last awaiting step in step_results
            for sr in mem.step_results:
                if sr.get("tool") == tool_name and sr.get("status") == "AWAITING_APPROVAL":
                    sr["status"] = "COMPLETED"
                    sr["summary"] = exec_res["summary"]

            mem.log("Execution", "INFO", exec_res["summary"])
            self.jobs.update_progress(
                job_id=linked_job["job_id"],
                status="RUNNING",
                current_step=len(executed_actions),
                total_steps=linked_job["total_steps"],
                completed_steps=mem.step_results,
                memory_snapshot=mem.to_snapshot(),
                executed_actions=executed_actions,
                pending_approval_id=None,
            )

            if resume_remaining and len(executed_actions) < linked_job["total_steps"]:
                resumed_result = self.execute_job(linked_job["job_id"])
                return {
                    "status": "executed",
                    "summary": exec_res["summary"],
                    "data": exec_res["data"],
                    "approval_id": approval_id,
                    "resumed_result": resumed_result,
                }

            # All steps done right after this approval
            steps = [PlanStep.from_dict(s) for s in linked_job["plan"]]
            plan = ExecutionPlan(
                understood_intent=linked_job["user_request"],
                planner_mode=linked_job["mode"],
                steps=steps,
                tools_selected=list(dict.fromkeys(s.tool_name for s in steps)),
            )
            verification = self.verifier.verify(plan=plan, memory=mem, awaiting_approval=False)
            mem.set_stage("Execution", "completed")
            mem.set_stage("Verification", "completed" if verification.passed else "failed")
            mem.set_stage("Final Result", "completed")
            proof = self._compute_proof_of_value(plan, mem, 0)
            final_msg = self._compose_final_response(plan, mem, verification, proof)
            self.history.update_task_completion(
                task_id=task_id,
                status="COMPLETED",
                verification_status=verification.status,
                final_result=final_msg,
            )
            self.jobs.update_progress(
                job_id=linked_job["job_id"],
                status="COMPLETED",
                current_step=len(executed_actions),
                total_steps=linked_job["total_steps"],
                completed_steps=mem.step_results,
                memory_snapshot=mem.to_snapshot(),
                executed_actions=executed_actions,
                pending_approval_id=None,
                completed_at=utc_now_iso(),
            )
            self.memory_store.record_task_outcome(
                task_id=task_id,
                user_request=linked_job["user_request"],
                tools_used=plan.tools_selected,
                status="COMPLETED",
                summary=final_msg,
                user_id=linked_job.get("user_id", DEFAULT_USER_ID),
            )
            resumed_result = self._build_result_from_job(self.jobs.get_job(linked_job["job_id"]) or linked_job)
            return {
                "status": "executed",
                "summary": exec_res["summary"],
                "data": exec_res["data"],
                "approval_id": approval_id,
                "resumed_result": resumed_result,
            }

        if task_id:
            self.history.update_task_completion(
                task_id=task_id,
                status="COMPLETED",
                verification_status="PASSED",
                final_result=exec_res["summary"],
            )
        return {
            "status": "executed",
            "summary": exec_res["summary"],
            "data": exec_res["data"],
            "approval_id": approval_id,
        }

    def _build_step_arguments(
        self,
        step: PlanStep,
        task_id: str,
        user_request: str,
        mode: str,
        ai_provider: str,
        memory: AgentMemory,
    ) -> dict[str, Any]:
        args = dict(step.arguments)
        run_dir = Path(memory.run_output_dir) if memory.run_output_dir else None

        if step.tool_name == "excel_updater":
            tabular = memory.tool_outputs.get("excel_analyzer") or memory.tool_outputs.get("csv_analyzer")
            args["analysis_data"] = tabular
            args["task_id"] = task_id
            args["output_dir"] = str(run_dir or WORKBOOKS_DIR)
        elif step.tool_name == "report_generator":
            args.update(
                {
                    "task_id": task_id,
                    "user_request": user_request,
                    "mode": mode,
                    "context_data": memory.build_report_context(),
                    "step_summaries": memory.step_results,
                    "charts": memory.charts,
                    "output_dir": str(run_dir or REPORTS_DIR),
                }
            )
        elif step.tool_name == "file_organizer":
            if args.pop("organize_run_outputs", False) and run_dir is not None:
                args["directory_path"] = str(run_dir)
        elif step.tool_name == "file_verifier":
            paths = [a["path"] for a in memory.artifacts if a.get("path")]
            args["file_paths"] = paths
        elif step.tool_name == "text_summarizer":
            args["ai_provider"] = ai_provider

        return args

    def _build_result_from_job(
        self,
        job: dict[str, Any],
        duplicate_prevented: bool = False,
    ) -> ExecutionResult:
        steps = [PlanStep.from_dict(s) for s in job["plan"]]
        plan = ExecutionPlan(
            understood_intent=job["user_request"],
            planner_mode=job["mode"],
            steps=steps,
            tools_selected=list(dict.fromkeys(s.tool_name for s in steps)),
        )
        memory = AgentMemory.from_snapshot(job["memory_snapshot"])
        awaiting = job["status"] == "WAITING_FOR_APPROVAL"
        verification = self.verifier.verify(plan=plan, memory=memory, awaiting_approval=awaiting)
        task_detail = self.history.get_task_details(job["task_id"])
        final_resp = (
            task_detail["final_result"]
            if task_detail and task_detail.get("final_result")
            else self._compose_final_response(plan, memory, verification, {})
        )
        pending_id = job.get("pending_approval_id")
        pending_details = self.approvals.get_request(pending_id) if pending_id else None
        status_map = {"WAITING_FOR_APPROVAL": "AWAITING_APPROVAL"}
        mapped_status = status_map.get(job["status"], job["status"])
        return ExecutionResult(
            task_id=job["task_id"],
            job_id=job["job_id"],
            user_request=job["user_request"],
            status=mapped_status,
            mode=plan.planner_mode,
            plan=plan,
            memory=memory,
            verification=verification,
            final_response=final_resp,
            pending_approval_id=pending_id,
            pending_approval_details=pending_details,
            error_message=job.get("error_message"),
            stage_states=dict(memory.stage_states),
            proof_of_value=self._compute_proof_of_value(plan, memory, 0),
            duplicate_prevented=duplicate_prevented,
        )

    @staticmethod
    def _compute_proof_of_value(
        plan: ExecutionPlan,
        memory: AgentMemory,
        actual_duration_ms: int,
    ) -> dict[str, Any]:
        tabular = memory.tool_outputs.get("excel_analyzer") or memory.tool_outputs.get("csv_analyzer")
        wb_update = memory.tool_outputs.get("excel_updater")
        org = memory.tool_outputs.get("file_organizer")
        verifier = memory.tool_outputs.get("file_verifier")

        rows = int(tabular.get("row_count", 0)) if tabular else 0
        sheets = int(tabular.get("worksheet_count", 1)) if tabular else 0
        missing = int(tabular.get("total_missing_values", 0)) if tabular else 0
        dups = int(tabular.get("duplicate_count", 0)) if tabular else 0

        # Explicitly labeled estimate of manual effort (never presented as a measured benchmark)
        est_minutes = 2.0
        if tabular:
            est_minutes += 4.0 + (rows / 25.0)
        if "excel_updater" in plan.tools_selected:
            est_minutes += 5.0
        if "report_generator" in plan.tools_selected:
            est_minutes += 5.0
        if "file_organizer" in plan.tools_selected:
            est_minutes += 2.5

        step_ms = sum(int(s.get("duration_ms", 0)) for s in memory.step_results)
        measured_ms = max(actual_duration_ms, step_ms)

        return to_json_safe(
            {
                "before": {
                    "source_file": tabular.get("file_name") if tabular else "N/A",
                    "rows": rows,
                    "worksheets": sheets,
                    "missing_values_found": missing,
                    "duplicate_records_found": dups,
                    "estimated_manual_minutes": round(est_minutes, 1),
                    "estimate_disclaimer": "Estimated manual baseline based on typical spreadsheet audit & reporting steps.",
                },
                "after": {
                    "actual_automation_seconds": round(measured_ms / 1000.0, 3),
                    "updated_workbook": wb_update.get("updated_workbook_path") if wb_update else None,
                    "summary_sheet_added": bool(wb_update and "Summary" in wb_update.get("worksheets", [])),
                    "artifacts_generated": len(memory.artifacts),
                    "files_organized": org.get("moved_count", 0) if org else 0,
                    "files_verified": verifier.get("verified_count", 0) if verifier else 0,
                },
            }
        )

    @staticmethod
    def _compose_final_response(
        plan: ExecutionPlan,
        memory: AgentMemory,
        verification: VerificationResult,
        proof: dict[str, Any],
    ) -> str:
        lines = [
            f"### Execution Complete ({plan.planner_mode})",
            "",
            f"**Intent:** {plan.understood_intent}",
            "",
            "#### Verified Findings",
        ]
        for step in memory.step_results:
            lines.append(f"- **Step {step['step_number']} ({step['tool']}):** {step['summary']}")

        tabular = memory.tool_outputs.get("excel_analyzer") or memory.tool_outputs.get("csv_analyzer")
        if tabular:
            metrics = tabular.get("sales_metrics", {})
            lines.extend(["", "#### Key Dataset Highlights"])
            if tabular.get("worksheet_names"):
                lines.append(f"- **Worksheets:** {', '.join(tabular['worksheet_names'])} (Primary: `{tabular.get('primary_worksheet')}`)")
            if "total_revenue" in metrics:
                lines.append(f"- **Total Revenue:** ${metrics['total_revenue']:,.2f}")
                lines.append(f"- **Average Sales:** ${metrics['average_sales']:,.2f}")
            if "top_selling_product" in metrics:
                top = metrics["top_selling_product"]
                lines.append(f"- **Top-Selling Product:** {top['product']} (${top['revenue']:,.2f})")
            lines.append(
                f"- **Data Quality:** {tabular.get('total_missing_values', 0)} missing value(s), "
                f"{tabular.get('duplicate_count', 0)} duplicate row(s)"
            )

        wb_out = memory.tool_outputs.get("excel_updater")
        if wb_out and wb_out.get("updated_workbook_path"):
            lines.extend(
                [
                    "",
                    "#### Updated Excel Workbook",
                    f"- **Saved Copy:** `{Path(wb_out['updated_workbook_path']).name}` (Original preserved untouched)",
                    f"- **Worksheets:** {', '.join(wb_out.get('worksheets', []))}",
                ]
            )

        txt_out = memory.tool_outputs.get("text_summarizer")
        if txt_out:
            lines.extend(["", "#### Document Summary", f"{txt_out.get('executive_summary', '')}"])

        calc_out = memory.tool_outputs.get("calculator")
        if calc_out:
            lines.extend(["", f"#### Calculation Result: `{calc_out.get('expression')}` = **{calc_out.get('result')}**"])

        if proof and proof.get("after"):
            lines.extend(
                [
                    "",
                    "#### Automation Value Summary",
                    f"- **Actual Execution Time:** {proof['after']['actual_automation_seconds']}s "
                    f"(vs. estimated ~{proof['before']['estimated_manual_minutes']} min manual effort — *estimate*)",
                ]
            )

        lines.extend(["", f"**Verification Status:** `{verification.status}` — {verification.summary}"])
        return "\n".join(lines)
