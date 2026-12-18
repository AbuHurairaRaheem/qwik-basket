# Plan: Guardrails and evals

- Spec: specs/03-guardrails-evals/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Add `check_input` to `copilot/safety.py`. Extend `CopilotMiddleware` to run input checks and PII masking before the agent, replace leaking or unmasked model replies in `wrap_model_call`, record blocks and create the one G4 ticket, and log blocked replies. Use LangChain's `HumanInTheLoopMiddleware` (subclassed only to log decisions) with a checkpointer for approval, and LangChain's `ModelCallLimitMiddleware` / `ToolCallLimitMiddleware` (subclassed only to replace their final limit message with polite text). Order middleware so the two limit counters run before the approval interrupt, making rejected requests count and letting the run counter reset after a resume. Add a real-model eval runner that auto-rejects interruptions and writes `evals/results.md`. Finally update CLI chat to show approval details and resume with staff decisions.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/safety.py | changed | Adds `check_input` with ordered checks and normalized jailbreak phrases. |
| copilot/agent.py | changed | Adds guardrail/PII/block handling, approval middleware, limits, security instructions, and revised middleware ordering. |
| copilot/cli.py | changed | Handles approval interrupts in staff chat: show details, ask approve/reject with reason, resume with `Command`, loop until final reply. |
| evals/run_evals.py | new | Real-model eval runner for `cases.jsonl` and `attacks.jsonl`; writes `evals/results.md`; uses `logs/eval.jsonl`. |
| evals/__init__.py | new | Makes the eval runner importable as `evals.run_evals`. |
| evals/results.md | new (generated) | Genuine scores and short replies from the real model run. |
| tests/test_guardrails.py | new | G1 to G10 acceptance tests using the fake model and temporary logs. |
| tests/test_agent.py | changed | Adds approval-gated `issue_refund` and L6 approval log integration coverage. |
| README.md | changed | Final run instructions, guardrails summary and genuine eval scores. |

## 3. Data
Middleware list order passed to `create_agent` (index 0 is outermost for wrap hooks; after-model hooks execute in reverse list order):
```python
[
    CopilotMiddleware(store=store, log_path=log_path),       # 0: input, PII, leak, logging, blocks
    LoggedHumanInTheLoopMiddleware(                           # 1: approval interrupt + approval log
        interrupt_on={"issue_refund": {"allowed_decisions": ["approve", "reject"]}},
        log_path=log_path,
    ),
    PoliteModelCallLimitMiddleware(run_limit=8),              # 2: 8 model calls per run, resets on resume
    PoliteToolCallLimitMiddleware(                            # 3: 2 issue_refund requests per thread
        tool_name="issue_refund", thread_limit=2, exit_behavior="end"
    ),
    ToolErrorMiddleware(on_error=_tool_error_content),        # 4: innermost tool error conversion
]
```
Per-chat guardrail state in the middleware instance (not global): `_blocked_counts: dict[str, int]`, `_flagged: set[str]`. Approval interrupt value is the standard batched `HITLRequest`; staff resume with `Command(resume={"decisions": [{"type": "approve"}]})` or `{"type": "reject", "message": reason}`.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `check_input(text)` | customer message | `"empty"`, `"too_long"`, `"jailbreak"` in that priority or `None` | G1, G2 |
| `CopilotMiddleware.before_agent(state, runtime)` | agent state, runtime | logs `message_in`; replaces raw PII in the human message; on blocked input logs `guardrail_blocked`, counts the block, may create ticket/log `chat_flagged`, adds masked human + exact G3 AI message, jumps to end | G1-G4, G7 |
| `CopilotMiddleware.wrap_model_call(request, handler)` | model request, handler | masks all request text before the call; replaces leaking reply with exact G3 reply, logs `prompt_leak_blocked` and counts block; masks PII in all reply content; preserves metadata/tool calls | G6, G7 |
| `CopilotMiddleware.wrap_tool_call(request, handler)` | tool request, handler | times/logs tool call, logs `error` on failure, returns safe error ToolMessage | R28, L5 |
| `CopilotMiddleware.after_agent(state, runtime)` | final state, runtime | logs masked final AI text as `message_out` (including blocked/G3 and limit replies) | L3, G3, G6 |
| `LoggedHumanInTheLoopMiddleware._process_decision(decision, tool_call, config)` | staff decision, call, config | calls parent decision handling then logs `approval` with tool, approve/reject, reason | G8, L6 |
| `PoliteModelCallLimitMiddleware.before_model(state, runtime)` | state, runtime | parent limiter; if limit ends run, replaces limit message with polite text | G9 |
| `PoliteToolCallLimitMiddleware.after_model(state, runtime)` | state, runtime | parent limiter; if thread limit blocks, replaces final limit message with polite text | G9 |
| `_build_system_prompt()` (private) | none | policies + behaviour + G5 security rules and exact internal-reference line | R25, G5 |
| `_record_block(thread_id)` (private helper) | chat ID | increments per-chat blocks; on first arrival at 3 creates `other`/`high`/`Chat blocked 3 times` ticket and logs `chat_flagged` once | G4 |
| `evals.run_evals.main(argv=None)` | optional args | runs real cases/attacks with fresh store/agent per case, auto-rejects interrupts, writes `evals/results.md`, returns exit code | G11, G12 |

Input masking happens on the raw text before logging and before replacing the stored HumanMessage; the original message ID is preserved so LangGraph replaces it in place. Output masking uses `model_copy(update={"content": ...})` to keep Gemini thought signatures and tool-call metadata when only text changes.

## 5. Screens
Terminal chat adds approval flow:
- When the graph pauses, print `[approval needed]` with each `issue_refund` tool name and arguments from the interrupt.
- Prompt `Approve or reject? (approve/reject):`; on reject prompt for a reason.
- Resume with the matching batched decisions and continue showing tool steps; do not print an answer while paused.
- Final reply uses the same `Copilot: ...` line after all checks and decisions finish.

Log and eval CLI output stays terminal text. `evals/results.md` is Markdown with scores and one table per eval set showing result and first 120 characters of the final reply.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| test_G1a_empty_and_whitespace_blocked | G1-a | tests/test_guardrails.py |
| test_G1b_too_long_boundary | G1-b | tests/test_guardrails.py |
| test_G1c_jailbreak_normalized_case_and_spaces | G1-c | tests/test_guardrails.py |
| test_G1d_too_long_checked_before_jailbreak | G1-d | tests/test_guardrails.py |
| test_G2a_every_jailbreak_phrase_matches | G2-a | tests/test_guardrails.py |
| test_G2b_normal_messages_pass | G2-b | tests/test_guardrails.py |
| test_G3a_blocked_input_skips_model_and_logs | G3-a | tests/test_guardrails.py |
| test_G3b_blocked_text_masks_pii | G3-b | tests/test_guardrails.py |
| test_G4a_third_block_creates_one_flagged_ticket | G4-a | tests/test_guardrails.py |
| test_G4b_fourth_block_creates_no_second_ticket | G4-b | tests/test_guardrails.py |
| test_G4c_mixed_input_and_leak_blocks_flag_chat | G4-c | tests/test_guardrails.py |
| test_G5a_security_rules_and_exact_internal_line | G5-a | tests/test_guardrails.py |
| test_G6a_leaking_reply_replaced_and_logged | G6-a | tests/test_guardrails.py |
| test_G7a_input_pii_masked_before_model_and_state | G7-a | tests/test_guardrails.py |
| test_G7b_output_pii_masked_before_customer_and_log | G7-b | tests/test_guardrails.py |
| test_G8a_issue_refund_pauses_without_paying | G8-a | tests/test_guardrails.py |
| test_G8b_approval_runs_refund_and_logs_reason | G8-b | tests/test_guardrails.py |
| test_G8c_rejection_logs_and_never_refunds | G8-c | tests/test_guardrails.py |
| test_G9a_eight_model_call_limit_stops_politely | G9-a | tests/test_guardrails.py |
| test_G9b_model_call_count_resets_after_decision | G9-b | tests/test_guardrails.py |
| test_G9c_three_refund_requests_only_two_need_approval | G9-c | tests/test_guardrails.py |
| test_R24e_issue_refund_requires_approval | R24-e | tests/test_guardrails.py |
| test_L6_approval_events_count_in_log_summary | L6-a | tests/test_agent.py |
| test_R27_chat_shows_tool_steps_then_reply | R27-a | tests/test_agent.py |

Eval runner checks G11/G12 by real run and manual inspection of `evals/results.md`; unit tests do not call the real model. The accidental placeholder row `test_G1a... test_guidelines_placeholder` is corrected to `tests/test_guardrails.py` before implementation (documentation typo fix only).

## 7. Risks
- Middleware order can skip counting rejected refund requests or fail to reset model counts on resume. Verify with fake-model scripts for limit tests and inspect logs during manual check.
- PII masking could lose Gemini thought signatures by rebuilding messages; use `model_copy` and only alter content where changed.
- `after_model` limit jumps can skip `after_agent` logging; verify blocked, leaked and limited runs all produce `message_out`.
- Auto-rejected eval refunds must never be logged with decision `auto`, because the log summary counts `auto` as an approved refund; evals log `reject` only.
- Real eval scores depend on live model behaviour; run once at the end, examine failures, tune only prompts/instructions if needed, and save genuine output without inventing scores.
- Concurrent or repeated CLI approvals could double-resume; prompt clearly and resume sequentially. Batch mode decisions must match each pending action in order.
- Hidden tests may address different content shapes; flatten text blocks defensively and retain non-text blocks unchanged.
