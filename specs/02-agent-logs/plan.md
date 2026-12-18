# Plan: Support chat agent and logs

- Spec: specs/02-agent-logs/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Use LangChain 1.x `create_agent` with a scripted-testable model injected by the caller, five plain tool closures around the existing `Store`, and one custom middleware for message/tool logging plus LangChain's `ToolErrorMiddleware` for broken tools. Store logs as JSON Lines in `copilot/logs.py`. Provide a small CLI with `chat` and `logs`. Feature 3 will extend the same middleware/tool setup with input checks, PII handling, leak blocking, approval and limits rather than replacing it.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/logs.py | new | `log_event` and `summarize_logs`; recursive PII masking, truncation, JSONL storage and summary counts. |
| copilot/agent.py | new | `TOOL_NAMES`, five tools, system instructions from `data/policies.md`, logging/error middleware and `build_agent`. |
| copilot/cli.py | new | `chat` loop with tool-step display and `logs` / `logs --last N` commands. |
| tests/test_logs.py | new | L1 to L7 acceptance and edge tests. |
| tests/test_agent.py | new | R24 to R29 and L5/L8 integration tests using the fake model. |
| README.md | changed | Filled at the end; not part of the core feature logic. |

## 3. Data
Log record shape:
```python
{
    "time": "2026-12-21T14:05:09",
    "level": "INFO",
    "event": "tool_call",
    "thread_id": "3f2a...",
    "tool": "get_order",
    "args": {"order_id": "[PHONE]"},  # masked recursively
    "ok": True,
    "ms": 2,
}
```
Agent state is LangGraph's message state stored by the passed checkpointer (an `InMemorySaver` when none is supplied), isolated by `thread_id`.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `log_event(path, event, level="INFO", **fields)` | file path, event, level, detail fields | the written dict; appends one JSON line with `time`, `level`, `event` and masked details | L1 to L5 |
| `summarize_logs(path)` | file path | exactly `messages_in`, `messages_out`, `tool_calls`, `tool_errors`, `blocked`, `refunds_approved`, `refunds_rejected`, `errors` | L7 |
| `TOOL_NAMES` | none | exact list of the five tool names | R24 |
| `build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl")` | model, store, optional checkpointer, log path | LangChain agent with the five tools, instructions, logging, tool-error handling and a checkpointer | R24 to R29 |
| `_build_system_prompt()` (private) | none | policies text plus behaviour instructions | R25 |
| `_build_tools(store)` (private) | store | five `@tool` functions calling matching store methods and returning JSON text | R24 |
| `_tool_error_content(exc, request)` (private) | exception, tool request | safe error guidance for the model | R28 |
| CLI `chat` | terminal input | interactive replies; `new`, `exit` | R26, R27 |
| CLI `logs [--last N]` | optional count | summary or last N readable lines | L8 |

Logging middleware order in Feature 2: `[CopilotMiddleware, ToolErrorMiddleware]`. The copilot middleware is outermost around tool calls: it times the handler and logs `tool_call` with `ok` false when the tool result has error status. `before_agent` logs `message_in` and `after_agent` logs the final `message_out`. The model wrapper uses only the passed model. Feature 3 inserts guardrail, approval and limit middleware around this base.

Tools return JSON text for dicts/lists, `"not found"` for a missing order, and never raise out of the chat if wrapped by the error middleware. Tool docstrings state what each tool does, when to use it and what each input means.

CLI chat uses `agent.stream(..., stream_mode="updates")` to print tool steps when model tool calls or tool results arrive. It reads the final state after streaming ends and prints only the last reply. `new` creates a new UUID thread ID; `exit` stops.

## 5. Screens
Terminal only:
- `chat`: prompts `You: `, prints `[tool] <name> <args>` style steps, then `Copilot: <final reply>`, with `new` and `exit` controls.
- `logs`: prints all eight summary counts.
- `logs --last N`: prints up to the last N log lines as readable `time LEVEL event key=value ...` text.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| test_L1_log_event_writes_one_json_line | L1-a | tests/test_logs.py |
| test_L2_log_line_has_iso_time_level_event_thread | L2-a | tests/test_logs.py |
| test_L3_supported_events_and_levels | L3-a | tests/test_logs.py |
| test_L4_log_masks_pii_in_text_and_nested_values | L4-a | tests/test_logs.py |
| test_L4_log_truncates_long_message_and_blocked_text | L4-b | tests/test_logs.py |
| test_L5_tool_call_fields_logged | L5-a | tests/test_agent.py |
| test_L7_summary_counts_every_event_exactly | L7-a | tests/test_logs.py |
| test_L7_summary_missing_file_returns_zeros | L7-b | tests/test_logs.py |
| test_R24_agent_binds_exact_tool_names | R24-a | tests/test_agent.py |
| test_R24_get_order_tool_returns_masked_order | R24-b | tests/test_agent.py |
| test_R24_find_products_and_check_refund_tools | R24-c, R24-d | tests/test_agent.py |
| test_R24_create_ticket_tool_returns_store_result | R24-f | tests/test_agent.py |
| test_R25_system_prompt_has_policies_and_behaviour | R25-a | tests/test_agent.py |
| test_R26_same_chat_remembers_and_other_chat_does_not | R26-a, R26-b | tests/test_agent.py |
| test_R28_broken_tool_keeps_chat_alive_and_logs_error | R28-a | tests/test_agent.py |
| test_L8_cli_logs_summary_and_last_lines | L8-a | tests/test_agent.py |

Additional edge tests: malformed/blank lines skipped in summary, log folder creation, error-level count independent of event name, missing log file for `--last`. R24-e approval and L6 approval logging are implemented and tested with Feature 3 guardrails. R27 manual streaming check uses the CLI with the real key after Feature 3.

## 7. Risks
- Tool closures might accidentally capture a shared mutable object; each `build_agent` call gets its own tools bound to the passed store, and checkpointer state is isolated by thread ID.
- LangChain tool injection could rename or reorder tools; assert bound names and order with the fake model.
- Logging raw `args` or exception messages could leak PII; all strings pass through `mask_pii` recursively before writing, and tool errors return only safe text.
- Streaming could print intermediate answers; only tool steps are printed while streaming, and the final reply is taken from completed state after all middleware.
- `logs --last` with a missing or short file must not crash; clamp count and handle missing files.
