"""Support chat agent, tools and middleware for QuickBasket (R24 to R29)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, ToolErrorMiddleware
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import BaseTool, tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.config import get_config
from langgraph.errors import GraphBubbleUp

from copilot.logs import log_event
from copilot.safety import mask_pii
from copilot.store import Store

__all__ = ["TOOL_NAMES", "build_agent"]

TOOL_NAMES: list[str] = [
    "get_order",
    "find_products",
    "check_refund",
    "issue_refund",
    "create_ticket",
]

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_DEFAULT_LOG_PATH = "logs/copilot.jsonl"


def _current_thread_id() -> str:
    """Return the active chat's thread ID from LangGraph's runtime config."""
    try:
        config = get_config()
    except RuntimeError:
        return "default"
    configurable = config.get("configurable") or {}
    thread_id = configurable.get("thread_id")
    return str(thread_id) if thread_id is not None else "default"


def _content_text(content: Any) -> str:
    """Flatten string or block-list message content into plain text."""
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


def _json_text(value: Any) -> str:
    """Serialize a tool result as text for the model."""
    return json.dumps(value, ensure_ascii=False, default=str)


def _build_system_prompt() -> str:
    """Build the instructions: supplied store policies plus behaviour rules (R25)."""
    policies = (_DATA_DIR / "policies.md").read_text(encoding="utf-8").strip()
    return (
        "You are the QuickBasket support copilot for QuickBasket staff. "
        "Help staff answer customer questions accurately and safely.\n\n"
        "## QuickBasket store policies\n"
        f"{policies}\n\n"
        "## How to behave\n"
        "- Use the provided tools for every order, product, refund and ticket "
        "fact. Never invent order data, prices, dates, stock or refund decisions.\n"
        "- Check a refund with check_refund before promising it. Only delivered "
        "orders can be refunded under the store rules.\n"
        "- Reply in the customer's language: English, Urdu or Roman Urdu.\n"
        "- Talk only about QuickBasket orders, products, delivery, refunds and "
        "support. Politely decline unrelated topics.\n"
        "- When you cannot solve a problem with the tools, create a ticket with "
        "create_ticket and tell the customer.\n"
        "- If a tool fails, apologise, do not invent an answer, offer a support "
        "ticket, and continue the chat politely.\n"
    )


def _build_tools(store: Store) -> list[BaseTool]:
    """Create the five agent tools bound to ``store`` (R24)."""

    @tool
    def get_order(order_id: str) -> str:
        """Look up one QuickBasket order and return its masked details as JSON.

        Use this for any question about an order's status, items, totals, dates
        or delivery note. ``order_id`` is the order reference a customer gives,
        in any accepted form such as ``QB-1001``, ``qb1001`` or ``QB 1001``.
        Returns "not found" when the order does not exist.
        """
        order = store.get_order(order_id)
        if order is None:
            return "not found"
        return _json_text(order)

    @tool
    def find_products(query: str) -> str:
        """Search QuickBasket products by part of the name or SKU.

        Use this for product availability, price or stock questions. ``query``
        is the product words or SKU fragment to search for, ignoring case.
        Returns a JSON list of up to five matching products with price and stock.
        """
        return _json_text(store.find_products(query))

    @tool
    def check_refund(order_id: str, sku: str, reason: str) -> str:
        """Check whether one item line in an order is eligible for a refund.

        Use this before promising a refund or asking staff to approve one.
        ``order_id`` is the order reference in any accepted form; ``sku`` is the
        item's SKU from that order; ``reason`` is one of damaged, wrong_item,
        missing, expired, not_working or changed_mind. Returns JSON with
        ``eligible``, ``amount`` and ``message``.
        """
        return _json_text(store.check_refund(order_id, sku, reason))

    @tool
    def issue_refund(order_id: str, sku: str, reason: str) -> str:
        """Issue a refund for one eligible item line after staff approval.

        Use this only after check_refund says the item is eligible and the
        required staff approval process allows it. ``order_id`` is the order
        reference, ``sku`` is the item's SKU in that order, and ``reason`` is
        one of damaged, wrong_item, missing, expired, not_working or
        changed_mind. Returns JSON with the refund number and amount, or an error.
        """
        return _json_text(store.issue_refund(order_id, sku, reason))

    @tool
    def create_ticket(
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
    ) -> str:
        """Create a support ticket when the copilot cannot solve the problem.

        ``summary`` is a one-line description of 1 to 200 characters;
        ``category`` is order_status, refund, delivery_problem, product_question,
        complaint or other; ``priority`` is low, normal, high or urgent; and the
        optional ``order_id`` is the related order reference if one exists.
        Returns JSON with the ticket number, or an error.
        """
        result = store.create_ticket(summary, category, priority, order_id)
        return _json_text(result)

    return [get_order, find_products, check_refund, issue_refund, create_ticket]


def _tool_error_content(exc: Exception, request: Any) -> str:
    """Return safe, non-leaking guidance when a tool raises (R28)."""
    tool_call = getattr(request, "tool_call", {}) or {}
    name = str(tool_call.get("name", "tool"))
    return (
        f"The {name} tool failed with {type(exc).__name__}. Apologise to the "
        "customer, offer to create a support ticket, and do not invent data."
    )


class CopilotMiddleware(AgentMiddleware):
    """Log chat messages and tool calls safely around the agent loop (L1-L5)."""

    def __init__(self, log_path: str | Path = _DEFAULT_LOG_PATH) -> None:
        super().__init__()
        self.log_path = str(log_path)

    def before_agent(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        """Log an incoming customer message with masked text and original length."""
        messages = state.get("messages", []) if isinstance(state, dict) else []
        human_messages = [
            message for message in messages if message.__class__.__name__ == "HumanMessage"
        ]
        if not human_messages:
            return None
        text = _content_text(human_messages[-1].content)
        log_event(
            self.log_path,
            "message_in",
            thread_id=_current_thread_id(),
            text=mask_pii(text),
            chars=len(text),
        )
        return None

    def after_agent(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        """Log the final assistant reply after all middleware checks complete."""
        messages = state.get("messages", []) if isinstance(state, dict) else []
        final_ai = next(
            (message for message in reversed(messages) if isinstance(message, AIMessage)),
            None,
        )
        if final_ai is not None:
            log_event(
                self.log_path,
                "message_out",
                thread_id=_current_thread_id(),
                text=mask_pii(_content_text(final_ai.content)),
            )
        return None

    def wrap_tool_call(self, request: Any, handler: Any) -> Any:
        """Time, log and safely contain every tool call (L5, R28)."""
        thread_id = _current_thread_id()
        tool_call = getattr(request, "tool_call", {}) or {}
        name = str(tool_call.get("name", "tool"))
        args = tool_call.get("args", {})
        started = time.perf_counter()
        try:
            result = handler(request)
        except GraphBubbleUp:
            raise
        except Exception as exc:
            elapsed_ms = int(round((time.perf_counter() - started) * 1000))
            content = _tool_error_content(exc, request)
            log_event(
                self.log_path,
                "tool_call",
                thread_id=thread_id,
                tool=name,
                args=args,
                ok=False,
                ms=elapsed_ms,
            )
            log_event(
                self.log_path,
                "error",
                level="ERROR",
                thread_id=thread_id,
                where=name,
                error=content,
            )
            return ToolMessage(
                content=content,
                tool_call_id=str(tool_call.get("id", "")),
                name=name,
                status="error",
            )

        elapsed_ms = int(round((time.perf_counter() - started) * 1000))
        failed = isinstance(result, ToolMessage) and result.status == "error"
        log_event(
            self.log_path,
            "tool_call",
            thread_id=thread_id,
            tool=name,
            args=args,
            ok=not failed,
            ms=elapsed_ms,
        )
        if failed:
            log_event(
                self.log_path,
                "error",
                level="ERROR",
                thread_id=thread_id,
                where=name,
                error=_content_text(result.content),
            )
        return result


def build_agent(
    model: Any,
    store: Store,
    checkpointer: Any = None,
    log_path: str | Path = _DEFAULT_LOG_PATH,
) -> Any:
    """Build the QuickBasket support agent with tools, logs and checkpointer.

    ``model`` is always supplied by the caller (a real model only from
    :mod:`copilot.config`, or the fake model in tests). When ``checkpointer``
    is None, a fresh in-memory saver is created so each built agent starts
    without another agent's chats.
    """
    if checkpointer is None:
        checkpointer = InMemorySaver()

    middleware = [
        CopilotMiddleware(log_path=log_path),
        ToolErrorMiddleware(on_error=_tool_error_content),
    ]
    return create_agent(
        model=model,
        tools=_build_tools(store),
        system_prompt=_build_system_prompt(),
        middleware=middleware,
        checkpointer=checkpointer,
    )
