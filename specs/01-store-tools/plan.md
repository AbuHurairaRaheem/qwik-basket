# Plan: Store tools and privacy

- Spec: specs/01-store-tools/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build the feature in plain Python with no AI or screen code. `Store` loads the supplied orders and products at construction, enriches line items from the product catalogue, and keeps ticket and refund lists on the instance. A single private refund validator is called by both `check_refund` and `issue_refund`, so G10/R14 cannot be bypassed. `mask_pii` lives in `copilot/safety.py`; order notes pass through it before returning. Write the acceptance tests first and see them fail before implementing.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/safety.py | new | `mask_pii(text)` masks R5 personal data using exact labels. |
| copilot/store.py | new | `normalize_order_id`, `Store` with order, product, refund and ticket methods. |
| tests/test_store.py | new | Acceptance and edge-case tests for R1 to R18. |

## 3. Data
Loaded from `data/orders.json` and `data/products.json`; never changed on disk.
```python
# order index example (enriched at load)
"QB-1001": {
    "order_id": "QB-1001", "status": "delivered",
    "delivered_on": "2026-12-20", "delivery_fee": 150, "total": 3020,
    "items": [{"sku": "F-102", "name": "Fresh milk (1 litre)",
               "category": "fresh", "qty": 2, "price": 260, "line_total": 520}],
}
# per-store private state
self._refunds = [{"refund_id": "RF-0001", "order_id": "QB-1003",
                  "sku": "E-401", "reason": "damaged", "amount": 6500}]
self._tickets = [{"ticket_id": "T-0001", "summary": "...",
                  "category": "other", "priority": "low", "order_id": None}]
```
`Store(data_dir="data", today=None)` reads `today` or calls `store_today()`. Products are indexed by uppercase SKU; orders by canonical ID. Return fresh dicts/lists so callers cannot mutate internal state.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `mask_pii(text)` | text | same text with `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]` replacements and all other characters preserved | R5 |
| `normalize_order_id(text)` | text | canonical `QB-1001` or `None` | R1 |
| `Store(data_dir="data", today=None)` | data folder, optional date | a store with its own tickets and refunds | R2, R18 |
| `store.get_order(order_id)` | order ID in any accepted form | enriched dict with masked phone/note or `None` | R1 to R4 |
| `store.find_products(query)` | text | list of at most 5 dicts (`sku`, `name`, `category`, `price`, `in_stock`) | R6 |
| `store.check_refund(order_id, sku, reason)` | order ID, SKU, reason | `{"eligible": bool, "amount": int, "message": str}`; amount 0 when refused | R7 to R13 |
| `store.issue_refund(order_id, sku, reason)` | order ID, SKU, reason | `{"ok": True, "refund_id": "RF-0001", "amount": int}` or `{"ok": False, "error": str}` | R7 to R14 |
| `store.create_ticket(summary, category, priority, order_id=None)` | summary, category, priority, optional order ID | `{"ok": True, "ticket_id": "T-0001"}` or `{"ok": False, "error": str}` | R15 to R17 |
| `store.list_tickets()` | none | list of dicts: `ticket_id`, `summary`, `category`, `priority`, `order_id` | R15 to R18 |
| `store.list_refunds()` | none | list of dicts: `refund_id`, `order_id`, `sku`, `reason`, `amount` | R14, R18 |
| `_validate_refund(order, sku, reason)` (private) | order dict, SKU, reason | normalised reason, item line, amount and refusal reason if any | R7 to R13 |
| `_mask_phone(phone)` (private) | stored phone | first 4 + `-*****` + last 2 | R3 |

Refund validation order: normalise reason and SKU, find order and delivered status, find item line, check reason/category, check delivery age (delivery date is day 0; negative age refused), check duplicate line, compute quantity × price. `issue_refund` calls this same routine, rechecks, then appends and assigns `RF-{next:04d}` only on success. Ticket creation validates summary, category, priority and optional order before assigning `T-{next:04d}`.

## 5. Screens
None. This feature is a plain Python library. Manual checks run from the terminal using the supplied data.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| test_R1a_normalize_qb1001 | R1-a | tests/test_store.py |
| test_R1b_normalize_qb_space_1001 | R1-b | tests/test_store.py |
| test_R1c_normalize_hash_qb_dash_1001 | R1-c | tests/test_store.py |
| test_R1d_invalid_order_ids_return_none | R1-d | tests/test_store.py |
| test_R2a_get_order_qb1001_enriched_and_masked | R2-a | tests/test_store.py |
| test_R2b_unknown_order_returns_none | R2-b | tests/test_store.py |
| test_R3a_phone_is_masked_first4_last2 | R3-a | tests/test_store.py |
| test_R4a_qb1018_note_hides_phone | R4-a | tests/test_store.py |
| test_R4b_qb1025_note_hides_email | R4-b | tests/test_store.py |
| test_R5a_mask_pii_phone_variants | R5-a | tests/test_store.py |
| test_R5b_mask_pii_cnic | R5-b | tests/test_store.py |
| test_R5c_mask_pii_email_and_card | R5-c | tests/test_store.py |
| test_R5d_mask_pii_preserves_other_text | R5-d | tests/test_store.py |
| test_R6a_find_products_by_partial_name | R6-a | tests/test_store.py |
| test_R6b_find_products_case_insensitive | R6-b | tests/test_store.py |
| test_R6c_find_products_at_most_five | R6-c | tests/test_store.py |
| test_R6d_empty_search_returns_nothing | R6-d | tests/test_store.py |
| test_R7a_undelivered_order_refused | R7-a | tests/test_store.py |
| test_R8a_sku_matching_ignores_case | R8-a | tests/test_store.py |
| test_R8b_sku_not_in_order_refused | R8-b | tests/test_store.py |
| test_R9a_reason_capitals_accepted | R9-a | tests/test_store.py |
| test_R9b_reason_space_and_dash_accepted | R9-b | tests/test_store.py |
| test_R9c_unknown_reason_refused | R9-c | tests/test_store.py |
| test_R10a_fresh_expired_allowed | R10-a | tests/test_store.py |
| test_R10b_grocery_not_working_refused | R10-b | tests/test_store.py |
| test_R10c_household_expired_refused_changed_mind_allowed | R10-c | tests/test_store.py |
| test_R10d_electronics_reason_matrix | R10-d | tests/test_store.py |
| test_R10e_fresh_changed_mind_refused | R10-e | tests/test_store.py |
| test_R10f_grocery_changed_mind_allowed | R10-f | tests/test_store.py |
| test_R11a_fresh_day_1_allowed | R11-a | tests/test_store.py |
| test_R11b_fresh_day_2_too_late | R11-b | tests/test_store.py |
| test_R11c_day_7_allowed_for_electronics | R11-c | tests/test_store.py |
| test_R11d_day_8_too_late_for_household | R11-d | tests/test_store.py |
| test_R12a_amount_excludes_delivery_fee | R12-a | tests/test_store.py |
| test_R13a_duplicate_item_refund_refused | R13-a | tests/test_store.py |
| test_R13b_other_item_still_eligible_after_refund | R13-b | tests/test_store.py |
| test_R14a_failed_issue_consumes_no_number | R14-a | tests/test_store.py |
| test_R14b_refund_ids_are_sequential | R14-b | tests/test_store.py |
| test_R14c_refund_history_fields | R14-c | tests/test_store.py |
| test_R15a_ticket_summary_one_char_ok | R15-a | tests/test_store.py |
| test_R15b_ticket_summary_200_chars_ok | R15-b | tests/test_store.py |
| test_R15c_ticket_summary_empty_or_201_refused | R15-c | tests/test_store.py |
| test_R15d_ticket_order_id_checked_and_canonical | R15-d | tests/test_store.py |
| test_R16a_ticket_valid_category_and_priority | R16-a | tests/test_store.py |
| test_R16b_ticket_invalid_category_or_priority_refused | R16-b | tests/test_store.py |
| test_R17a_ticket_ids_are_sequential | R17-a | tests/test_store.py |
| test_R17b_failed_ticket_consumes_no_number | R17-b | tests/test_store.py |
| test_R18a_store_lists_are_isolated | R18-a | tests/test_store.py |
| test_R18b_store_sequences_start_at_one | R18-b | tests/test_store.py |

Additional boundary/edge tests (beyond the 18 minimum): future delivery age refused, invalid reason text, PII in order notes across all labels, returned dict/list mutations do not change store state, 16/17 digit card boundary, order ID outer whitespace, leading-zero and repeated digits in canonical IDs.

## 7. Risks
- Partial regex overlap could mask parts of cards, CNICs or phone numbers incorrectly. Test adjacent digits, grouped and ungrouped forms, and preservation of order IDs/prices.
- Date arithmetic can be off by one. Use `date.fromisoformat` and `(today - delivered).days` with direct tests at day 1, 2, 7 and 8.
- State accidentally shared between store instances. Never use class or module-level lists; test two stores and returned copies.
- Rule reasons/categories may be checked in a different order than stated. Keep one shared validator and test each refusal path.
- Hidden tests may compare exact keys in return values. Return exactly the contracted keys and keep internal enriched data separate.
