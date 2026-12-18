"""Setup tests for S7: data, fake model and environment settings."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool

from tests.fakes import scripted_model

ROOT = Path(__file__).resolve().parent.parent


def test_S7_data_files_load_25_orders_and_20_products() -> None:
    orders = json.loads((ROOT / "data" / "orders.json").read_text(encoding="utf-8"))
    products = json.loads((ROOT / "data" / "products.json").read_text(encoding="utf-8"))
    assert len(orders) == 25
    assert len(products) == 20


def test_S7_fake_model_calls_one_tool_inside_agent() -> None:
    @tool
    def lookup(code: str) -> str:
        """Look up a fictional code."""
        return f"found:{code}"

    model = scripted_model(
        {"name": "lookup", "args": {"code": "QB-1001"}, "content": ""},
        "The lookup is done.",
    )
    agent = create_agent(model=model, tools=[lookup])
    result = agent.invoke({"messages": [{"role": "user", "content": "Check QB-1001"}]})

    messages = result["messages"]
    tool_messages = [m for m in messages if isinstance(m, ToolMessage)]
    assert tool_messages and tool_messages[0].content == "found:QB-1001"
    assert isinstance(messages[-1], AIMessage)
    assert messages[-1].content == "The lookup is done."
    assert model.call_count == 2
    assert model.seen_messages[0][-1].content == "Check QB-1001"
    assert "lookup" in model.bound_tool_names


def test_S7_settings_are_read_from_environment_and_missing_key_is_clear(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from copilot import config

    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("STORE_TODAY", "2026-12-21")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")

    assert config.store_today() == "2026-12-21"
    model = config.get_model()
    assert model is not None

    monkeypatch.delenv("GOOGLE_API_KEY")
    with pytest.raises(RuntimeError, match="GOOGLE_API_KEY"):
        config.get_model()
