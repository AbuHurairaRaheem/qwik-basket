# Tasks: Support chat agent and logs

- Plan: specs/02-agent-logs/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (L1 to L8, R24 to R29): Write failing log and agent tests | Files: tests/test_logs.py, tests/test_agent.py | Done when: `uv run pytest tests/test_logs.py tests/test_agent.py` fails because `copilot.logs` and `copilot.agent` do not exist yet.
- [ ] 2 (L1 to L4, L7): Implement JSONL logging, recursive PII masking, truncation and summary | Files: copilot/logs.py | Done when: log tests pass and raw PII never appears in a line.
- [ ] 3 (R24, R28): Implement the five tools, tool error middleware and tool-call logging | Files: copilot/agent.py | Done when: tool-name, tool-result and broken-tool tests pass.
- [ ] 4 (R25, R26): Implement policy instructions, message logging, memory and checkpointer isolation | Files: copilot/agent.py | Done when: prompt, same-chat and different-chat tests pass.
- [ ] 5 (R27, L8): Implement terminal chat with tool-step display and log commands | Files: copilot/cli.py | Done when: CLI log tests pass and chat handles `new` and `exit`.
- [ ] 6 (R29, R27): Check model injection, streaming flow and manual CLI behaviour | Files: copilot/cli.py, README.md | Done when: fake-model tests never call a real model and the chat manual check shows tool steps before reply.
- [ ] Last: Run `uv run pytest`, verify manual Part 7 checks, set spec status to Done | Done when: all tests are green and every acceptance result matches the brief.
