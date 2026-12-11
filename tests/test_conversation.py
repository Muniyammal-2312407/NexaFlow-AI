"""Tests for SQLite ConversationRepository, multi-turn ConversationEngine, and Live Activity snapshots."""

from pathlib import Path

from agent.conversation import ConversationEngine, build_activity_snapshot
from config import SAMPLE_DATA_DIR
from database.conversations import ConversationRepository


def test_conversation_persistence_search_and_new_chat(tmp_path: Path) -> None:
    db_file = tmp_path / "conv_persist.db"
    repo1 = ConversationRepository(db_path=db_file)
    c1 = repo1.create_conversation(user_id="student_1", title="Q1 Sales Audit")
    repo1.add_message(c1["conversation_id"], "user", "Analyze sales revenue")
    repo1.add_message(c1["conversation_id"], "assistant", "Revenue is $39,305.00")

    # New Chat creates fresh conversation without deleting c1
    c2 = repo1.create_conversation(user_id="student_1", title="New Conversation")
    assert c2["conversation_id"] != c1["conversation_id"]

    # Simulate app restart with fresh repository instance
    repo2 = ConversationRepository(db_path=db_file)
    all_convs = repo2.list_conversations(user_id="student_1")
    assert len(all_convs) == 2

    found = repo2.list_conversations(user_id="student_1", search_query="revenue")
    assert len(found) == 1
    assert found[0]["conversation_id"] == c1["conversation_id"]
    msgs = repo2.list_messages(c1["conversation_id"])
    assert len(msgs) == 2
    assert msgs[1]["content"] == "Revenue is $39,305.00"


def test_multi_turn_clarification_upload_context_merge_and_approval(tmp_path: Path) -> None:
    db_file = tmp_path / "conv_engine.db"
    engine = ConversationEngine(db_path=db_file)
    conv = engine.convs.create_conversation(user_id="student_1")
    cid = conv["conversation_id"]

    # Turn 1: Ambiguous/file-missing request -> Agent asks for upload
    t1 = engine.handle_user_turn(cid, "Analyze my sales Excel.", ai_provider="local")
    assert t1["execution_result"] is None
    assert t1["assistant_message"]["message_type"] == "clarification"
    assert "upload" in t1["assistant_message"]["content"].lower()

    # Turn 2: User uploads Excel workbook without repeating instructions -> Agent inspects worksheets
    t2 = engine.handle_user_turn(
        cid,
        "",
        uploaded_file_path=SAMPLE_DATA_DIR / "sample_sales.xlsx",
        ai_provider="local",
    )
    assert t2["assistant_message"]["message_type"] == "file_inspection"
    assert "2 worksheet" in t2["assistant_message"]["content"].lower()

    # Turn 3: User adds incremental instruction -> Agent combines context & executes, pausing for approval
    t3 = engine.handle_user_turn(cid, "Also generate a summary sheet.", ai_provider="local")
    res = t3["execution_result"]
    assert res is not None
    assert res.status == "AWAITING_APPROVAL"
    assert res.pending_approval_details["action_type"] == "excel_workbook_update"
    assert "summary sheet" in res.user_request.lower()
    assert "analyze my sales excel" in res.user_request.lower()

    # Verify Live Activity snapshot accurately reports waiting for approval
    snap = build_activity_snapshot(result=res)
    stage_map = {s["label"]: s["status"] for s in snap["stages"]}
    assert stage_map["Understanding request"] == "Completed"
    assert stage_map["Waiting for approval"] == "Waiting for approval"
    assert stage_map["Preparing final response"] == "Waiting"

    # Turn 4: Approve in conversation -> executes workbook update, verifies, completes!
    app_out = engine.handle_approval_in_conversation(
        conversation_id=cid,
        approval_id=res.pending_approval_id,
        approved=True,
    )
    res_done = app_out["execution_result"]
    assert res_done is not None
    assert res_done.status == "COMPLETED"
    assert app_out["assistant_message"]["message_type"] == "execution_result"

    # Cleanup generated workbook artifact
    for art in res_done.memory.artifacts:
        p = Path(art["path"])
        if p.exists():
            p.unlink()

    # Turn 5: Follow-up Q&A grounded in real tool outputs
    t5 = engine.handle_user_turn(cid, "What was the top-selling product?", ai_provider="local")
    assert t5["execution_result"] is None
    assert "Laptop Pro 15" in t5["assistant_message"]["content"]


def test_conversation_rejection_cancels_cleanly(tmp_path: Path) -> None:
    db_file = tmp_path / "conv_reject.db"
    engine = ConversationEngine(db_path=db_file)
    conv = engine.convs.create_conversation(user_id="student_1")
    cid = conv["conversation_id"]

    t1 = engine.handle_user_turn(
        cid,
        "Analyze sample_sales.xlsx and update the workbook with a summary sheet.",
        uploaded_file_path=SAMPLE_DATA_DIR / "sample_sales.xlsx",
        ai_provider="local",
    )
    res = t1["execution_result"]
    assert res is not None and res.status == "AWAITING_APPROVAL"

    rej = engine.handle_approval_in_conversation(
        conversation_id=cid,
        approval_id=res.pending_approval_id,
        approved=False,
    )
    assert rej["outcome"]["status"] == "rejected"
    assert "cancelled" in rej["assistant_message"]["content"].lower()
