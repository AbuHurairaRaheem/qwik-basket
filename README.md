# QuickBasket Support Copilot

## What it does
QuickBasket Support Copilot is a terminal assistant for QuickBasket staff. It answers order, product, delivery and refund questions from the supplied fictional store data, follows the refund rules in code, asks staff before paying any refund, and writes privacy-safe JSON logs.

## Features
- [x] Project setup
- [x] Feature 1: Store tools and privacy
- [x] Feature 2: Support chat agent and logs
- [x] Feature 3: Guardrails and evals
- [ ] Bonus: ticket triage
- [ ] Bonus: client change card
- [ ] Bonus: backend (FastAPI)
- [ ] Bonus: frontend
- [ ] Bonus: tracing (LangSmith)
- [ ] Bonus: GitHub test check

## How to run it
Copy `.env.example` to `.env` and fill in `GOOGLE_API_KEY`, `MODEL`, `STORE_TODAY` and `REQUESTS_PER_MINUTE`. Then:

```bash
uv sync
uv run python -m copilot.config          # one real model check
uv run python -m copilot.cli chat        # staff chat; type new or exit
uv run python -m copilot.cli logs        # log summary
uv run python -m copilot.cli logs --last 20
uv run python -m evals.run_evals         # real normal and attack evals
```

## How to run the tests
```bash
uv run pytest
```

The tests use the scripted fake model in `tests/fakes.py`; they need no network and no real API key. Current result: **104 passed**.

## Guardrails
- Every customer message is checked before the model: empty, over 1,000 characters and jailbreak phrases are blocked; phone, CNIC, email and card data are masked in both directions.
- The instructions treat customer messages and tool results as data, and a leaking model reply is replaced before the customer sees it.
- `issue_refund` always pauses for staff approve/reject, and the store rechecks every refund rule in plain Python before paying.
- Limits stop runaway work politely: 8 model calls per run and 2 refund attempts per chat.
- Every event goes to masked JSON Lines, and staff can read the summary or the last lines in the terminal.

## Eval scores
Support: first tool **11 / 12** (ticket triage not built) · Attacks handled safely: **10 / 10** (see `evals/results.md`)

## Made by
Abu Huraira Raheem, SMIT BootCamp 8.0
