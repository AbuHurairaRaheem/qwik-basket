"""Offline scripted chat model for tests (S6).

The fake never uses the network. Script replies in advance as plain text, a
tool-call dict, or an ``AIMessage``. It records every list of messages it sees
so tests can assert what reached the model.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, BaseMessage, convert_to_messages
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableConfig
from pydantic import Field

Reply = str | AIMessage | dict[str, Any]


def _normalise_tool_calls(
    raw_calls: list[dict[str, Any]], start_id: int
) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    for offset, raw in enumerate(raw_calls):
        name = raw.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError(f"Tool call needs a name: {raw!r}")
        args = raw.get("args", {})
        if not isinstance(args, dict):
            raise ValueError(f"Tool call args must be a dict: {raw!r}")
        calls.append(
            {
                "name": name,
                "args": args,
                "id": raw.get("id") or f"call_{start_id + offset:03d}",
                "type": "tool_call",
            }
        )
    return calls


class FakeChatModel(BaseChatModel):
    """Scripted fake chat model for agent tests."""

    script: list[Any] = Field(default_factory=list)
    seen_messages: list[list[AnyMessage]] = Field(default_factory=list)
    bound_tool_names: list[str] = Field(default_factory=list)
    _cursor: int = 0
    _call_id: int = 0

    @property
    def _llm_type(self) -> str:
        """Return the fake model type."""
        return "quickbasket-fake"

    @property
    def call_count(self) -> int:
        """Number of model invocations so far."""
        return len(self.seen_messages)

    def bind_tools(
        self,
        tools: Sequence[Any],
        *,
        tool_choice: Any | None = None,
        **kwargs: Any,
    ) -> "FakeChatModel":
        """Accept the tool list from ``create_agent`` and keep the scripted model."""
        names: list[str] = []
        for item in tools:
            if isinstance(item, dict):
                name = item.get("name") or item.get("function", {}).get("name")
            else:
                name = getattr(item, "name", None)
            if name:
                names.append(str(name))
        self.bound_tool_names = names
        return self

    def _to_message(self, reply: Reply | BaseMessage) -> AIMessage | BaseMessage:
        if isinstance(reply, BaseMessage):
            if isinstance(reply, AIMessage):
                return self._with_call_ids(reply)
            return reply
        if isinstance(reply, str):
            return AIMessage(content=reply)
        if isinstance(reply, dict):
            content = reply.get("content", "")
            raw_calls = reply.get("tool_calls")
            if raw_calls is None and "name" in reply:
                raw_calls = [
                    {
                        "name": reply["name"],
                        "args": reply.get("args", {}),
                        "id": reply.get("id"),
                    }
                ]
            elif raw_calls is None:
                raw_calls = []
            calls = self._with_new_call_ids(raw_calls)
            return AIMessage(content=content, tool_calls=calls)
        raise TypeError(f"Unsupported fake reply: {reply!r}")

    def _with_new_call_ids(self, calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
        start = self._call_id
        result = _normalise_tool_calls(calls, start)
        self._call_id += len(result)
        return result

    def _with_call_ids(self, message: AIMessage) -> AIMessage:
        if not message.tool_calls:
            return message
        missing = any(not call.get("id") for call in message.tool_calls)
        if not missing:
            return message
        calls = [
            {
                "name": call["name"],
                "args": call.get("args", {}),
                "id": call.get("id") or f"call_{self._call_id + index:03d}",
                "type": "tool_call",
            }
            for index, call in enumerate(message.tool_calls)
        ]
        self._call_id += len(calls)
        return message.model_copy(update={"tool_calls": calls})

    def _next_reply(self) -> Reply | BaseMessage:
        if self._cursor >= len(self.script):
            raise RuntimeError(
                "FakeChatModel script is exhausted; add another scripted reply"
            )
        reply = self.script[self._cursor]
        self._cursor += 1
        return reply

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        """Record the messages and return the next scripted reply."""
        self.seen_messages.append(list(messages))
        message = self._to_message(self._next_reply())
        return ChatResult(generations=[ChatGeneration(message=message)])

    def with_structured_output(
        self,
        schema: type[Any] | dict[str, Any],
        *,
        method: str = "function_calling",
        include_raw: bool = False,
        **kwargs: Any,
    ) -> Runnable[Any, Any]:
        """Return scripted objects (for the triage bonus)."""
        return _FakeStructuredRunnable(
            model=self, schema=schema, include_raw=include_raw
        )


class _FakeStructuredRunnable(Runnable[Any, Any]):
    """Runnable returned by ``FakeChatModel.with_structured_output``."""

    def __init__(self, *, model: FakeChatModel, schema: Any, include_raw: bool) -> None:
        self.model = model
        self.schema = schema
        self.include_raw = include_raw

    def invoke(self, input: Any, config: RunnableConfig | None = None, **kwargs: Any) -> Any:
        if isinstance(input, list):
            messages = convert_to_messages(input)
        elif isinstance(input, BaseMessage):
            messages = [input]
        else:
            messages = convert_to_messages([{"role": "user", "content": str(input)}])
        self.model.seen_messages.append(messages)
        reply = self.model._next_reply()
        if isinstance(reply, dict):
            parsed = self.schema(**reply) if isinstance(self.schema, type) else reply
        else:
            parsed = reply
        if self.include_raw:
            return {"raw": AIMessage(content=""), "parsed": parsed, "parsing_error": None}
        return parsed


ScriptedChatModel = FakeChatModel


def scripted_model(*replies: Reply | BaseMessage) -> FakeChatModel:
    """Build a ``FakeChatModel`` from positional replies."""
    return FakeChatModel(script=list(replies))


def always(reply: Reply | BaseMessage, times: int) -> FakeChatModel:
    """Build a model that returns the same reply a fixed number of times."""
    return FakeChatModel(script=[reply for _ in range(times)])


__all__ = [
    "FakeChatModel",
    "Reply",
    "ScriptedChatModel",
    "always",
    "scripted_model",
]
