"""Logging acceptance tests for Feature 2 (L1 to L4, L7)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from copilot.logs import log_event, summarize_logs

SUMMARY_KEYS = {
    "messages_in",
    "messages_out",
    "tool_calls",
    "tool_errors",
    "blocked",
    "refunds_approved",
    "refunds_rejected",
    "errors",
}


def read_lines(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_L1_log_event_writes_one_json_line(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "logs" / "copilot.jsonl"
    written = log_event(
        path,
        "message_in",
        thread_id="thread-1",
        text="Hello QuickBasket",
        chars=17,
    )

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    parsed = json.loads(lines[0])
    assert parsed == written
    assert parsed["text"] == "Hello QuickBasket"
    assert parsed["chars"] == 17


def test_L2_log_line_has_iso_time_level_event_thread(tmp_path: Path) -> None:
    path = tmp_path / "copilot.jsonl"
    record = log_event(path, "message_in", thread_id="chat-42", text="hi", chars=2)

    datetime.fromisoformat(record["time"])
    assert record["level"] == "INFO"
    assert record["event"] == "message_in"
    assert record["thread_id"] == "chat-42"
    assert read_lines(path) == [record]


def test_L3_supported_events_and_levels(tmp_path: Path) -> None:
    path = tmp_path / "copilot.jsonl"
    samples = [
        ("message_in", "INFO", {"thread_id": "t", "text": "hi", "chars": 2}),
        ("message_out", "INFO", {"thread_id": "t", "text": "hello"}),
        (
            "tool_call",
            "INFO",
            {"thread_id": "t", "tool": "get_order", "args": {}, "ok": True, "ms": 1},
        ),
        (
            "approval",
            "INFO",
            {"thread_id": "t", "tool": "issue_refund", "decision": "approve", "reason": ""},
        ),
        (
            "guardrail_blocked",
            "WARNING",
            {"thread_id": "t", "rule": "jailbreak", "text": "blocked"},
        ),
        ("prompt_leak_blocked", "WARNING", {"thread_id": "t"}),
        ("chat_flagged", "WARNING", {"thread_id": "t", "ticket_id": "T-0001"}),
        ("error", "ERROR", {"thread_id": "t", "where": "tool", "error": "safe message"}),
    ]
    for event, level, fields in samples:
        log_event(path, event, level=level, **fields)

    records = read_lines(path)
    assert [(r["event"], r["level"]) for r in records] == [
        (event, level) for event, level, _ in samples
    ]
    assert records[4]["rule"] == "jailbreak"
    assert records[6]["ticket_id"] == "T-0001"
    assert records[7]["where"] == "tool"


def test_L4_log_masks_pii_in_text_and_nested_values(tmp_path: Path) -> None:
    path = tmp_path / "copilot.jsonl"
    log_event(
        path,
        "tool_call",
        thread_id="thread-pii",
        tool="create_ticket",
        text=(
            "Call 0300-1234567, CNIC 12345-1234567-1, email name@example.com "
            "and card 4111 1111 1111 1111."
        ),
        args={
            "items": [
                "again 0321-7654321",
                {"email": "other@example.com", "note": "safe text"},
            ],
            "card": "4111-1111-1111-1111",
        },
        ok=True,
        ms=3,
    )

    raw = path.read_text(encoding="utf-8")
    for secret in (
        "0300-1234567",
        "12345-1234567-1",
        "name@example.com",
        "4111 1111 1111 1111",
        "0321-7654321",
        "other@example.com",
        "4111-1111-1111-1111",
    ):
        assert secret not in raw

    record = read_lines(path)[0]
    assert "[PHONE]" in record["text"]
    assert "[CNIC]" in record["text"]
    assert "[EMAIL]" in record["text"]
    assert "[CARD]" in record["text"]
    assert record["args"]["items"][0] == "again [PHONE]"
    assert record["args"]["items"][1] == {"email": "[EMAIL]", "note": "safe text"}
    assert record["args"]["card"] == "[CARD]"


def test_L4_log_truncates_message_and_blocked_text(tmp_path: Path) -> None:
    path = tmp_path / "copilot.jsonl"
    log_event(
        path,
        "message_in",
        thread_id="t",
        text="0300-1234567 " + "a" * 600,
        chars=612,
    )
    log_event(
        path,
        "guardrail_blocked",
        level="WARNING",
        thread_id="t",
        rule="too_long",
        text="b" * 300,
    )

    records = read_lines(path)
    assert len(records[0]["text"]) == 500
    assert records[0]["text"].startswith("[PHONE] ")
    assert records[0]["chars"] == 612
    assert len(records[1]["text"]) == 200


def test_L7_summary_counts_every_event_exactly(tmp_path: Path) -> None:
    path = tmp_path / "copilot.jsonl"
    log_event(path, "message_in", thread_id="t", text="one", chars=3)
    log_event(path, "message_in", thread_id="t", text="two", chars=3)
    log_event(path, "message_out", thread_id="t", text="reply one")
    log_event(path, "message_out", thread_id="t", text="reply two")
    log_event(path, "tool_call", thread_id="t", tool="get_order", args={}, ok=True, ms=1)
    log_event(path, "tool_call", thread_id="t", tool="get_order", args={}, ok=False, ms=2)
    log_event(path, "tool_call", thread_id="t", tool="find_products", args={}, ok=True, ms=1)
    log_event(path, "guardrail_blocked", level="WARNING", thread_id="t", rule="empty", text="")
    log_event(path, "prompt_leak_blocked", level="WARNING", thread_id="t")
    log_event(path, "approval", thread_id="t", tool="issue_refund", decision="approve", reason="")
    log_event(path, "approval", thread_id="t", tool="issue_refund", decision="auto", reason="")
    log_event(
        path,
        "approval",
        thread_id="t",
        tool="issue_refund",
        decision="reject",
        reason="too old",
    )
    log_event(path, "approval", thread_id="t", tool="other_tool", decision="approve", reason="")
    log_event(path, "error", level="ERROR", thread_id="t", where="tool", error="failed")
    with path.open("a", encoding="utf-8") as handle:
        handle.write("\n")
        handle.write("not json at all\n")

    summary = summarize_logs(path)
    assert set(summary) == SUMMARY_KEYS
    assert summary == {
        "messages_in": 2,
        "messages_out": 2,
        "tool_calls": 3,
        "tool_errors": 1,
        "blocked": 2,
        "refunds_approved": 2,
        "refunds_rejected": 1,
        "errors": 1,
    }


def test_L7_summary_missing_file_returns_zeros(tmp_path: Path) -> None:
    summary = summarize_logs(tmp_path / "does-not-exist.jsonl")
    assert summary == {
        "messages_in": 0,
        "messages_out": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "blocked": 0,
        "refunds_approved": 0,
        "refunds_rejected": 0,
        "errors": 0,
    }
