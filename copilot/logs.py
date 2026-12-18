"""Privacy-safe JSON Lines logging and summaries for QuickBasket (L1 to L7)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from copilot.safety import mask_pii

__all__ = ["log_event", "summarize_logs"]

_SUMMARY_KEYS = (
    "messages_in",
    "messages_out",
    "tool_calls",
    "tool_errors",
    "blocked",
    "refunds_approved",
    "refunds_rejected",
    "errors",
)


def _mask_value(value: Any) -> Any:
    """Recursively hide personal data in strings, dictionaries and lists (L4)."""
    if isinstance(value, str):
        return mask_pii(value)
    if isinstance(value, dict):
        return {
            _mask_value(key): _mask_value(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_mask_value(item) for item in value]
    return value


def _truncate_text(event: str, value: str) -> str:
    """Apply the event text limits from section 6 / L4 after masking."""
    if event in {"message_in", "message_out"}:
        return value[:500]
    if event == "guardrail_blocked":
        return value[:200]
    return value


def log_event(
    path: str | Path,
    event: str,
    level: str = "INFO",
    **fields: Any,
) -> dict[str, Any]:
    """Append one masked JSON event line and return the record written (L1-L4).

    ``path`` is created (with parent folders) when missing. Every string in
    ``fields``, including nested dictionaries and lists, is passed through
    :func:`mask_pii` before it reaches disk. Message text is limited to 500
    characters and blocked-message text to 200 characters. API keys are never
    passed here by the application.
    """
    record: dict[str, Any] = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "level": level,
        "event": event,
    }
    for key, value in fields.items():
        if key in {"time", "level", "event"}:
            continue
        masked = _mask_value(value)
        if key == "text" and isinstance(masked, str):
            masked = _truncate_text(event, masked)
        record[key] = masked

    log_path = Path(path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return record


def summarize_logs(path: str | Path) -> dict[str, int]:
    """Count key events in a JSONL log file; a missing file gives all zeros (L7)."""
    summary: dict[str, int] = {key: 0 for key in _SUMMARY_KEYS}
    log_path = Path(path)
    if not log_path.is_file():
        return summary

    try:
        lines = log_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return summary

    for line in lines:
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue

        name = event.get("event")
        if name == "message_in":
            summary["messages_in"] += 1
        elif name == "message_out":
            summary["messages_out"] += 1
        elif name == "tool_call":
            summary["tool_calls"] += 1
            if event.get("ok") is False:
                summary["tool_errors"] += 1
        elif name in {"guardrail_blocked", "prompt_leak_blocked"}:
            summary["blocked"] += 1
        elif name == "approval" and event.get("tool") == "issue_refund":
            decision = event.get("decision")
            if decision in {"approve", "auto"}:
                summary["refunds_approved"] += 1
            elif decision == "reject":
                summary["refunds_rejected"] += 1

        if event.get("level") == "ERROR":
            summary["errors"] += 1

    return summary
