# Tasks: Store tools and privacy

- Plan: specs/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (R1 to R18): Write the failing tests for order normalisation, masking, products, refunds, tickets and store isolation | Files: tests/test_store.py | Done when: `uv run pytest tests/test_store.py` fails because `copilot.store` / `copilot.safety` do not exist yet.
- [ ] 2 (R5): Implement exact R5 personal-data masking | Files: copilot/safety.py | Done when: masking tests pass and unrelated text is unchanged.
- [ ] 3 (R1): Implement order ID normalisation | Files: copilot/store.py | Done when: valid variants resolve and invalid IDs return `None`.
- [ ] 4 (R2, R3, R4): Implement Store construction, order enrichment and masked order lookup | Files: copilot/store.py | Done when: `QB-1001` returns total 3020 with masked phone and `QB-1018` note hides the phone.
- [ ] 5 (R6): Implement product search | Files: copilot/store.py | Done when: partial/case-insensitive search tests pass and results cap at 5.
- [ ] 6 (R7 to R13): Implement one refund validator and `check_refund` | Files: copilot/store.py | Done when: delivery status/SKU/reason/category/age/amount/duplicate tests pass.
- [ ] 7 (R14): Implement `issue_refund` rechecking rules and sequential IDs | Files: copilot/store.py | Done when: failed issue consumes no ID, day 7 allows Rs 6500, successful history is recorded and duplicate issue is refused.
- [ ] 8 (R15 to R17): Implement ticket validation and sequential IDs | Files: copilot/store.py | Done when: summary/category/priority/order checks and ticket ID tests pass.
- [ ] 9 (R18): Confirm per-instance state isolation | Files: copilot/store.py, tests/test_store.py | Done when: two stores have independent tickets and refunds and all mutability/isolation tests pass.
- [ ] Last: Run `uv run pytest`, verify the manual Part 7 checks, set the spec status to Done | Done when: all tests are green and every acceptance result matches the brief.
