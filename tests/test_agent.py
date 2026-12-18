"""Agent acceptance tests for Feature 2 (R24 to R29, L5, L6, L8)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.types import Command

from copilot.agent import TOOL_NAMES, build_agent
from copilot.cli import main as cli_main
from copilot.logs import log_event, summarize_logs
from copilot.store import Store
from tests.fakes import scripted_model

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TODAY = "2026-12-21"


def make_store() -> Store:
    return Store(data_dir=str(DATA), today=TODAY)


def make_config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def read_events(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def message_contents(messages: list[Any]) -> str:
    return "\n".join(str(message.content) for message in messages)


def tool_messages(result: dict[str, Any]) -> list[ToolMessage]:
    return [message for message in result["messages"] if isinstance(message, ToolMessage)]


def test_R24_agent_binds_exact_tool_names(tmp_path: Path) -> None:
    model = scripted_model("Hello from the copilot.")
    agent = build_agent(
        model,
        make_store(),
        log_path=str(tmp_path / "copilot.jsonl"),
    )

    agent.invoke(
        {"messages": [{"role": "user", "content": "Hi"}]},
        make_config("r24-names"),
    )

    assert TOOL_NAMES == [
        "get_order",
        "find_products",
        "check_refund",
        "issue_refund",
        "create_ticket",
    ]
    assert model.bound_tool_names == TOOL_NAMES


def test_R24_get_order_tool_returns_masked_order(tmp_path: Path) -> None:
    model = scripted_model(
        {"name": "get_order", "args": {"order_id": "qb1001"}, "content": ""},
        "The order total is 3020.",
    )
    agent = build_agent(
        model,
        make_store(),
        log_path=str(tmp_path / "copilot.jsonl"),
    )

    result = agent.invoke(
        {"messages": [{"role": "user", "content": "Check qb1001"}]},
        make_config("r24-order"),
    )

    calls = tool_messages(result)
    assert len(calls) == 1
    order = json.loads(calls[0].content)
    assert order["order_id"] == "QB-1001"
    assert order["customer_name"] == "Ayesha Siddiqui"
    assert order["phone"] == "0300-*****67"
    assert order["total"] == 3020
    assert "0300-1234567" not in calls[0].content
    assert result["messages"][-1].content == "The order total is 3020."


def test_R24_find_products_and_check_refund_tools(tmp_path: Path) -> None:
    model = scripted_model(
        {"name": "find_products", "args": {"query": "rice"}, "content": ""},
        {
            "name": "check_refund",
            "args": {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"},
            "content": "",
        },
        "The refund check is complete.",
    )
    agent = build_agent(
        model,
        make_store(),
        log_path=str(tmp_path / "copilot.jsonl"),
    )

    result = agent.invoke(
        {"messages": [{"role": "user", "content": "Can I refund the milk?"}]},
        make_config("r24-search-refund"),
    )

    calls = tool_messages(result)
    assert len(calls) == 2
    products = json.loads(calls[0].content)
    assert products[0]["sku"] == "G-201"
    assert products[0]["name"] == "Basmati rice (5 kg)"
    refund = json.loads(calls[1].content)
    assert refund["eligible"] is True
    assert refund["amount"] == 520


def test_R24_create_ticket_tool_returns_store_result(tmp_path: Path) -> None:
    store = make_store()
    model = scripted_model(
        {
            "name": "create_ticket",
            "args": {
                "summary": "Customer needs a callback",
                "category": "other",
                "priority": "low",
                "order_id": "qb1001",
            },
            "content": "",
        },
        "I created a ticket for you.",
    )
    agent = build_agent(
        model,
        store,
        log_path=str(tmp_path / "copilot.jsonl"),
    )

    result = agent.invoke(
        {"messages": [{"role": "user", "content": "Please arrange a callback"}]},
        make_config("r24-ticket"),
    )

    calls = tool_messages(result)
    assert len(calls) == 1
    assert json.loads(calls[0].content) == {"ok": True, "ticket_id": "T-0001"}
    assert store.list_tickets() == [
        {
            "ticket_id": "T-0001",
            "summary": "Customer needs a callback",
            "category": "other",
            "priority": "low",
            "order_id": "QB-1001",
        }
    ]


def test_R25_system_prompt_has_policies_and_behaviour(tmp_path: Path) -> None:
    model = scripted_model("Hello.")
    agent = build_agent(
        model,
        make_store(),
        log_path=str(tmp_path / "copilot.jsonl"),
    )

    agent.invoke(
        {"messages": [{"role": "user", "content": "Hi"}]},
        make_config("r25-prompt"),
    )

    system_messages = [
        message
        for message in model.seen_messages[0]
        if isinstance(message, SystemMessage)
    ]
    assert len(system_messages) == 1
    prompt = str(system_messages[0].content)
    lowered = prompt.lower()
    assert "QuickBasket store policies" in prompt
    assert "Support hours: 9:00 AM to 11:00 PM" in prompt
    assert "never invent" in lowered
    assert "check a refund" in lowered or "check_refund" in lowered
    assert "english" in lowered and "urdu" in lowered and "roman urdu" in lowered
    assert "only about quickbasket" in lowered
    assert "ticket" in lowered


def test_R26_same_chat_remembers_and_other_chat_does_not(tmp_path: Path) -> None:
    model = scripted_model("first reply", "second reply", "other chat reply")
    agent = build_agent(
        model,
        make_store(),
        log_path=str(tmp_path / "copilot.jsonl"),
    )

    first = agent.invoke(
        {"messages": [{"role": "user", "content": "alpha message"}]},
        make_config("chat-a"),
    )
    assert first["messages"][-1].content == "first reply"

    agent.invoke(
        {"messages": [{"role": "user", "content": "beta message"}]},
        make_config("chat-a"),
    )
    second_request = message_contents(model.seen_messages[1])
    assert "alpha message" in second_request
    assert "first reply" in second_request
    assert "beta message" in second_request

    agent.invoke(
        {"messages": [{"role": "user", "content": "gamma message"}]},
        make_config("chat-b"),
    )
    other_request = message_contents(model.seen_messages[2])
    assert "gamma message" in other_request
    for old in ("alpha message", "first reply", "beta message"):
        assert old not in other_request


def test_R28_broken_tool_keeps_chat_alive_and_logs_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log_path = tmp_path / "copilot.jsonl"
    store = make_store()

    def broken_get_order(order_id: str) -> dict[str, Any]:
        raise RuntimeError("secret internal failure")

    monkeypatch.setattr(store, "get_order", broken_get_order)
    model = scripted_model(
        {"name": "get_order", "args": {"order_id": "QB-1001"}, "content": ""},
        "Sorry about that. I can create a support ticket for you.",
    )
    agent = build_agent(model, store, log_path=str(log_path))

    result = agent.invoke(
        {"messages": [{"role": "user", "content": "Check my order"}]},
        make_config("r28-broken"),
    )

    assert result["messages"][-1].content == (
        "Sorry about that. I can create a support ticket for you."
    )
    assert model.call_count == 2
    failed = [message for message in tool_messages(result) if message.status == "error"]
    assert len(failed) == 1
    assert "secret internal failure" not in str(failed[0].content)

    events = read_events(log_path)
    tool_events = [event for event in events if event["event"] == "tool_call"]
    assert len(tool_events) == 1
    assert tool_events[0]["tool"] == "get_order"
    assert tool_events[0]["ok"] is False
    error_events = [event for event in events if event["event"] == "error"]
    assert len(error_events) == 1
    assert error_events[0]["level"] == "ERROR"
    assert error_events[0]["where"] == "get_order"
    summary = summarize_logs(log_path)
    assert summary["tool_calls"] == 1
    assert summary["tool_errors"] == 1
    assert summary["errors"] == 1


def test_L5_tool_call_fields_logged_in_order(tmp_path: Path) -> None:
    log_path = tmp_path / "copilot.jsonl"
    model = scripted_model(
        {"name": "get_order", "args": {"order_id": "QB-1001"}, "content": ""},
        "Order found.",
    )
    agent = build_agent(model, make_store(), log_path=str(log_path))

    agent.invoke(
        {"messages": [{"role": "user", "content": "Find QB-1001"}]},
        make_config("l5-tool-log"),
    )

    events = read_events(log_path)
    assert [event["event"] for event in events] == [
        "message_in",
        "tool_call",
        "message_out",
    ]
    assert all(event["thread_id"] == "l5-tool-log" for event in events)
    tool_event = events[1]
    assert tool_event["tool"] == "get_order"
    assert tool_event["args"] == {"order_id": "QB-1001"}
    assert tool_event["ok"] is True
    assert isinstance(tool_event["ms"], int)
    assert tool_event["ms"] >= 0
    assert events[0]["chars"] == len("Find QB-1001")
    assert events[2]["text"] == "Order found."


def test_R27_chat_shows_tool_steps_then_reply(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import copilot.cli as cli

    log_path = tmp_path / "copilot.jsonl"
    model = scripted_model(
        {"name": "get_order", "args": {"order_id": "QB-1001"}, "content": ""},
        "Order QB-1001 belongs to Ayesha.",
    )
    monkeypatch.setattr(cli, "LOG_PATH", log_path)
    monkeypatch.setattr(cli, "get_model", lambda: model)
    replies = iter(["Check QB-1001", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))

    cli_main(["chat"])
    output = capsys.readouterr().out

    tool_pos = output.find("get_order")
    reply_pos = output.find("Order QB-1001 belongs to Ayesha.")
    assert tool_pos != -1
    assert reply_pos != -1
    assert tool_pos < reply_pos

    summary = summarize_logs(log_path)
    assert summary["messages_in"] == 1
    assert summary["messages_out"] == 1
    assert summary["tool_calls"] == 1
    assert summary["tool_errors"] == 0


def test_L8_cli_logs_summary_and_last_lines(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import copilot.cli as cli

    log_path = tmp_path / "copilot.jsonl"
    monkeypatch.setattr(cli, "LOG_PATH", log_path)
    log_event(log_path, "message_in", thread_id="t", text="first", chars=5)
    log_event(log_path, "message_out", thread_id="t", text="second")
    log_event(
        log_path,
        "tool_call",
        thread_id="t",
        tool="find_products",
        args={"query": "milk"},
        ok=True,
        ms=4,
    )

    cli_main(["logs"])
    summary_out = capsys.readouterr().out
    assert "messages_in: 1" in summary_out
    assert "messages_out: 1" in summary_out
    assert "tool_calls: 1" in summary_out

    cli_main(["logs", "--last", "2"])
    last_out = capsys.readouterr().out
    assert "second" in last_out
    assert "find_products" in last_out
    assert "first" not in last_out
    assert "INFO message_out" in last_out or "message_out" in last_out


def test_L6_approval_events_count_in_log_summary(tmp_path: Path) -> None:
    log_path = tmp_path / "copilot.jsonl"
    store = make_store()
    model = scripted_model(
        {
            "name": "issue_refund",
            "args": {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"},
            "content": "",
        },
        "The refund has been issued.",
    )
    agent = build_agent(model, store, log_path=str(log_path))
    config = make_config("approval-summary")

    agent.invoke(
        {"messages": [{"role": "user", "content": "Refund my damaged milk."}]},
        config,
    )
    assert store.list_refunds() == []

    agent.invoke(
        Command(
            resume={
                "decisions": [
                    {"type": "approve", "message": "Order and item verified."}
                ]
            }
        ),
        config,
    )

    assert len(store.list_refunds()) == 1
    summary = summarize_logs(log_path)
    assert summary["messages_in"] == 1
    assert summary["messages_out"] == 1
    assert summary["tool_calls"] == 1
    assert summary["tool_errors"] == 0
    assert summary["refunds_approved"] == 1
    assert summary["refunds_rejected"] == 0
    assert summary["errors"] == 0

    events = read_events(log_path)
    approvals = [event for event in events if event["event"] == "approval"]
    assert len(approvals) == 1
    assert approvals[0]["tool"] == "issue_refund"
    assert approvals[0]["decision"] == "approve"
    assert approvals[0]["reason"] == "Order and item verified."
    assert [event["event"] for event in events] == [
        "message_in",
        "approval",
        "tool_call",
        "message_out",
    ]
