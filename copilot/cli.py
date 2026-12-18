"""Terminal commands for the QuickBasket support copilot (R27, L8)."""

from __future__ import annotations

import argparse
import json
import uuid
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage
from langgraph.types import Command

from copilot.agent import build_agent
from copilot.config import get_model
from copilot.logs import summarize_logs
from copilot.store import Store

__all__ = ["LOG_PATH", "main", "run_chat", "run_logs"]

LOG_PATH = Path("logs") / "copilot.jsonl"


def _content_text(content: Any) -> str:
    """Flatten message content into display text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and isinstance(block.get("text"), str):
                parts.append(block["text"])
        return "".join(parts)
    return str(content) if content is not None else ""


def _show_update(chunk: dict[str, Any]) -> None:
    """Show tool steps while the graph runs, never the answer early."""
    model_update = chunk.get("model")
    if isinstance(model_update, dict):
        for message in model_update.get("messages", []):
            if isinstance(message, AIMessage) and message.tool_calls:
                for call in message.tool_calls:
                    name = call.get("name", "tool")
                    args = call.get("args", {})
                    print(f"[tool] {name} {json.dumps(args, ensure_ascii=False)}")

    tool_update = chunk.get("tools")
    if isinstance(tool_update, dict):
        for message in tool_update.get("messages", []):
            name = getattr(message, "name", "tool")
            text = _content_text(getattr(message, "content", ""))
            preview = text if len(text) <= 160 else text[:157] + "..."
            print(f"[tool result] {name}: {preview}")


def _final_ai_text(agent: Any, config: dict[str, Any]) -> str | None:
    """Read the final assistant text from completed graph state."""
    state = agent.get_state(config)
    messages = state.values.get("messages", []) if state and state.values else []
    final_ai = next(
        (message for message in reversed(messages) if isinstance(message, AIMessage)),
        None,
    )
    if final_ai is None:
        return None
    return _content_text(final_ai.content)


def _pending_action_requests(
    agent: Any, config: dict[str, Any]
) -> list[dict[str, Any]]:
    """Return tool actions waiting for staff approval in this chat."""
    state = agent.get_state(config)
    requests: list[dict[str, Any]] = []
    for interrupt in getattr(state, "interrupts", ()) or ():
        value = getattr(interrupt, "value", interrupt)
        if isinstance(value, dict):
            requests.extend(value.get("action_requests", []))
    return requests


def _ask_for_decisions(
    action_requests: list[dict[str, Any]],
) -> list[dict[str, Any]] | None:
    """Show each pending action and collect approve/reject decisions in order."""
    decisions: list[dict[str, Any]] = []
    for request in action_requests:
        name = str(request.get("name", "tool"))
        args = request.get("args", {})
        print(f"[approval needed] {name} {json.dumps(args, ensure_ascii=False)}")
        while True:
            try:
                choice = input("Approve or reject? (approve/reject): ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
                return None

            if choice in {"approve", "a"}:
                decisions.append(
                    {"type": "approve", "message": "Approved by staff"}
                )
                break
            if choice in {"reject", "r"}:
                reason = ""
                while not reason:
                    try:
                        reason = input("Reason for rejection: ").strip()
                    except (EOFError, KeyboardInterrupt):
                        print()
                        return None
                    if not reason:
                        print("Please give a reason for the rejection.")
                decisions.append({"type": "reject", "message": reason})
                break
            print("Please type 'approve' or 'reject'.")
    return decisions


def _stream_updates(
    agent: Any,
    payload: Any,
    config: dict[str, Any],
) -> None:
    """Run one graph step and show tool activity while it works."""
    for chunk in agent.stream(
        payload,
        config=config,
        stream_mode="updates",
    ):
        if isinstance(chunk, dict):
            _show_update(chunk)


def run_chat() -> int:
    """Run the interactive staff chat; ``new`` starts a new chat, ``exit`` stops."""
    model = get_model()
    store = Store()
    agent = build_agent(model, store, log_path=LOG_PATH)
    thread_id = str(uuid.uuid4())

    print("QuickBasket Support Copilot")
    print("Type your message. Type 'new' for a new chat or 'exit' to stop.")

    while True:
        try:
            user_text = input("You: ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        command = user_text.strip().lower()
        if command == "exit":
            break
        if command == "new":
            thread_id = str(uuid.uuid4())
            print("Started a new chat.")
            continue

        config = {"configurable": {"thread_id": thread_id}}
        try:
            payload: Any = {
                "messages": [{"role": "user", "content": user_text}]
            }
            while True:
                _stream_updates(agent, payload, config)
                pending = _pending_action_requests(agent, config)
                if not pending:
                    break
                decisions = _ask_for_decisions(pending)
                if decisions is None:
                    return 0
                payload = Command(resume={"decisions": decisions})
            reply = _final_ai_text(agent, config)
        except Exception as exc:  # keep the terminal session alive
            print(f"Copilot: Sorry, something went wrong ({type(exc).__name__}).")
            continue

        if reply is not None:
            print(f"Copilot: {reply}")

    return 0


def _print_summary(summary: dict[str, int]) -> None:
    print("Log summary")
    for key, value in summary.items():
        print(f"{key}: {value}")


def _format_log_line(line: str) -> str:
    """Format one JSON log line as readable text for staff."""
    try:
        record = json.loads(line)
    except json.JSONDecodeError:
        return line
    core = {"time", "level", "event"}
    extras: list[str] = []
    for key, value in record.items():
        if key in core:
            continue
        if isinstance(value, (dict, list)):
            shown = json.dumps(value, ensure_ascii=False)
        else:
            shown = str(value)
        extras.append(f"{key}={shown}")
    head = f"{record.get('time', '')} {record.get('level', '')} {record.get('event', '')}".strip()
    return f"{head} {' '.join(extras)}".strip()


def _show_last_lines(path: Path, last: int) -> None:
    if last <= 0:
        return
    if not path.is_file():
        print(f"No log file yet: {path}")
        return
    lines = [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    selected = lines[-last:]
    if not selected:
        print("The log file is empty.")
        return
    print(f"Last {len(selected)} log line(s):")
    for line in selected:
        print(_format_log_line(line))


def run_logs(last: int | None = None) -> int:
    """Print the log summary and optionally the last N readable lines (L7, L8)."""
    path = Path(LOG_PATH)
    _print_summary(summarize_logs(path))
    if last is not None:
        _show_last_lines(path, last)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parse command line arguments and run ``chat`` or ``logs``."""
    parser = argparse.ArgumentParser(prog="python -m copilot.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("chat", help="start the staff support chat")

    logs_parser = subparsers.add_parser("logs", help="show the log summary")
    logs_parser.add_argument(
        "--last",
        type=int,
        default=None,
        metavar="N",
        help="also show the last N log lines in readable form",
    )

    args = parser.parse_args(argv)
    if args.command == "chat":
        return run_chat()
    if args.command == "logs":
        return run_logs(last=args.last)
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
