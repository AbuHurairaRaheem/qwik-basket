# Tasks: Guardrails and evals

- Plan: specs/03-guardrails-evals/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (G1 to G12): Write failing guardrail and limit tests, plus approval integration tests | Files: tests/test_guardrails.py, tests/test_agent.py | Done when: `uv run pytest tests/test_guardrails.py` fails because `check_input` and the guardrail middleware are not implemented yet.
- [ ] 2 (G1, G2): Implement `check_input` with ordered checks and normalized jailbreak phrases | Files: copilot/safety.py | Done when: all G1/G2 tests pass.
- [ ] 3 (G3, G6, G7, G4): Implement input blocking, PII masking, leak replacement, block counts and flagged ticket | Files: copilot/agent.py | Done when: G3/G4/G6/G7 tests pass and blocked/leaking runs skip or stop safely.
- [ ] 4 (G5): Add exact security instructions and internal-reference line to the system prompt | Files: copilot/agent.py | Done when: G5 test finds every required rule and the exact line.
- [ ] 5 (G8, L6): Add approval middleware, decision logging, middleware ordering and CLI approval flow | Files: copilot/agent.py, copilot/cli.py | Done when: pause, approve, reject, rejection logging and CLI tests pass.
- [ ] 6 (G9): Add model and tool call limits with polite stop messages | Files: copilot/agent.py | Done when: 8-call limit, reset-after-decision and 2-refund-attempt tests pass.
- [ ] 7 (G11, G12): Implement the real-model eval runner and results writer | Files: evals/run_evals.py, evals/__init__.py | Done when: offline import/compile is clean and helper logic is covered without real calls.
- [ ] 8 (G11, G12, README): Run unit tests, real model check, real evals once and fill README | Files: evals/results.md, README.md | Done when: all tests pass, real first-tool score is at least 9/12, attacks are 10/10, and results.md has genuine replies.
- [ ] Last: Run `uv run pytest`, verify manual Part 7 checks incl. approvals/new/exit/logs, tick tasks, set spec status Done | Done when: all tests are green and every acceptance result matches the brief.
