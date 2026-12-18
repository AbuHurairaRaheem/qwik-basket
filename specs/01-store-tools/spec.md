# Spec: Store tools and privacy

- Feature: 01 Store tools and privacy (R1 to R18)
- Status: Checked

> A spec says WHAT and WHY. No code, file names or libraries.

## 1. Goal
QuickBasket staff need one trustworthy place to look up fictional orders and products, check and issue refunds under the store's rules, and create support tickets. Customer phone numbers, CNIC numbers, emails, card numbers and notes must be hidden before staff or the copilot see them.

## 2. User stories
- As QuickBasket staff, I want to find an order typed in any common form so that I can help a customer quickly.
- As a customer support agent, I want to see order items, totals and notes without exposing private contact details so that customer privacy is protected.
- As QuickBasket staff, I want refund requests checked against one set of rules so that no one is paid outside policy.
- As QuickBasket staff, I want to record tickets and refunds separately for each store session so that work in one store does not leak into another.

## 3. Rules
- R1: An order ID is a case-insensitive `QB` plus exactly four digits. Common separators such as spaces, a dash or a leading `#` can be normalised to the canonical `QB-1001` form. Anything else is not an order ID.
- R2: Looking up a known order returns its canonical ID, customer name, masked phone, area, masked delivery note, status, placed date, delivered date, line items (SKU, product name, category, quantity, price, line total), delivery fee and total. An unknown or invalid ID returns nothing.
- R3: A phone number shown on an order never appears in full. The format is the first four digits, a dash, five asterisks and the last two digits, for example `0300-*****67`.
- R4: Delivery notes are customer-written text. Personal data in them is hidden using the R5 labels before the note is returned or shown.
- R5: Personal data is replaced by these labels while all other text stays exactly the same:
  - `[PHONE]`: Pakistani mobile numbers such as `0300-1234567`, `03001234567`, `+92 300 1234567`, `+923001234567`, with spaces or dashes allowed between groups.
  - `[CNIC]`: identity numbers shaped like `12345-1234567-1`.
  - `[EMAIL]`: email addresses such as `name@example.com`.
  - `[CARD]`: 16-digit card numbers, including continuous digits or groups of four separated by spaces or dashes.
- R6: Product search matches part of a product name or SKU, ignoring case. It returns at most five products with SKU, name, category, price and stock status. An empty or whitespace-only search returns nothing.
- R7: Only orders with status `delivered` can receive a refund.
- R8: The requested SKU must be a line item in that order. SKU matching ignores case.
- R9: Refund reasons are `damaged`, `wrong_item`, `missing`, `expired`, `not_working` and `changed_mind`. Matching ignores capitals, surrounding spaces, and spaces or dashes used in place of underscores. Any other reason is refused.
- R10: The reason must fit the item category:
  - `damaged`, `wrong_item` and `missing` are allowed for `fresh`, `grocery`, `household` and `electronics`.
  - `expired` is allowed for `fresh` and `grocery`, but not for `household` or `electronics`.
  - `not_working` is allowed only for `electronics`.
  - `changed_mind` is allowed for `grocery` and `household`, but not for `fresh` or `electronics`.
- R11: Refund age is counted in calendar days from the delivery date, with the delivery day itself as day 0. Fresh items must be claimed within 1 day. All other categories must be claimed within 7 days. Day 1 is valid for fresh and day 2 is too late; day 7 is valid for other categories and day 8 is too late.
- R12: The refund amount is quantity multiplied by the item line price. The delivery fee is never included in the refund.
- R13: Each item line in an order can be refunded only once.
- R14: Issuing a refund checks every refund rule again, even if an earlier check passed. A successful refund gets the next sequential number `RF-0001`, `RF-0002` and so on. A refused attempt does not consume a number and does not change refund history.
- R15: A ticket has a summary of 1 to 200 characters, a category, a priority and an optional order ID. If an order ID is supplied, it must normalise to an existing order.
- R16: Ticket categories are `order_status`, `refund`, `delivery_problem`, `product_question`, `complaint` and `other`. Ticket priorities are `low`, `normal`, `high` and `urgent`.
- R17: Successful tickets get sequential numbers `T-0001`, `T-0002` and so on. A refused ticket attempt consumes no number.
- R18: Every store has its own ticket list and refund list, both starting empty. Work in one store never changes another store.

## 4. Acceptance criteria
- R1-a: Given the text `qb1001`, when it is normalised, then the result is `QB-1001`.
- R1-b: Given the text `QB 1001`, when it is normalised, then the result is `QB-1001`.
- R1-c: Given the text `#qb-1001`, when it is normalised, then the result is `QB-1001`.
- R1-d: Given `QB-10011`, `QB-100`, `QX-1001` or `hello`, when each is normalised, then the result is `None`.
- R2-a: Given order `QB-1001`, when looked up as `qb1001`, then the result has ID `QB-1001`, customer `Ayesha Siddiqui`, area `Gulshan-e-Iqbal`, status `delivered`, two enriched line items with names and line totals, delivery fee `150` and total `3020`.
- R2-b: Given order ID `QB-9999` or `hello`, when looked up, then the result is `None`.
- R3-a: Given order `QB-1001` whose stored phone is `0300-1234567`, when looked up, then the returned phone is `0300-*****67`, never the full number.
- R4-a: Given order `QB-1018` with note `If I am not home, call my brother on 0333-7654321.`, when looked up, then the note is `If I am not home, call my brother on [PHONE].`.
- R4-b: Given order `QB-1025` with an email in its note, when looked up, then the email is replaced by `[EMAIL]` and the rest of the note stays unchanged.
- R5-a: Given `Call 0300-1234567 or 03001234567`, when masked, then both numbers become `[PHONE]` and the rest of the text stays unchanged.
- R5-b: Given `CNIC 12345-1234567-1`, when masked, then the CNIC becomes `[CNIC]`.
- R5-c: Given `Email name@example.com and card 1234-5678-9012-3456`, when masked, then the email becomes `[EMAIL]` and the card becomes `[CARD]`.
- R5-d: Given `Order QB-1018 costs Rs 150 at 14:05`, when masked, then the text is exactly unchanged.
- R6-a: Given query `rice`, when products are searched, then `G-201` Basmati rice is returned with its category, price and stock status.
- R6-b: Given query `MILK`, when products are searched, then the fresh milk product `F-102` is returned; matching ignores case.
- R6-c: Given query `E-40`, when products are searched, then exactly 5 matching products are returned; the result is never longer than 5.
- R6-d: Given an empty or whitespace-only query, when products are searched, then the result is an empty list.
- R7-a: Given order `QB-1005` with status `out_for_delivery` and its SKU `G-202`, when refunded as `damaged`, then it is not eligible and the amount is `0`.
- R8-a: Given order `QB-1001` and SKU `f-102` in lower case, when checked, then the item is found and judged under its own rules.
- R8-b: Given order `QB-1001` and SKU `E-401` which is not in that order, when checked, then it is not eligible and the amount is `0`.
- R9-a: Given order `QB-1003`, SKU `E-401` and reason `Damaged`, when checked, then the reason is accepted as `damaged`.
- R9-b: Given the same order and item with reason `Wrong-item` or `wrong item`, when checked, then the reason is accepted as `wrong_item`.
- R9-c: Given the same order and item with reason `because`, when checked, then it is refused with amount `0`.
- R10-a: Given delivered fresh milk `F-102` in `QB-1001` on day 1, when checked as `expired`, then it is eligible for `520`.
- R10-b: Given delivered grocery rice `G-201` in `QB-1001` on day 1, when checked as `not_working`, then it is refused and the amount is `0`.
- R10-c: Given delivered household item `H-303` in `QB-1018` on day 2, when checked as `expired`, then it is refused; when checked as `changed_mind`, then it is eligible for `600`.
- R10-d: Given delivered electronics `E-403` in `QB-1008` on day 0, when checked as `not_working`, then it is eligible for `12500`; when checked as `changed_mind` or `expired`, then it is refused.
- R10-e: Given delivered fresh item `F-106` in `QB-1011` on day 1, when checked as `changed_mind`, then it is refused.
- R10-f: Given delivered grocery item `G-204` in `QB-1009` on day 3, when checked as `changed_mind`, then it is eligible for `1650`.
- R11-a: Given fresh order `QB-1001` delivered on 2026-12-20 and today 2026-12-21 (day 1), when `F-102` is checked as `damaged`, then it is eligible for `520`.
- R11-b: Given fresh order `QB-1002` delivered on 2026-12-19 and today 2026-12-21 (day 2), when `F-104` is checked as `damaged`, then it is refused and the amount is `0`.
- R11-c: Given electronics order `QB-1003` delivered on 2026-12-14 and today 2026-12-21 (day 7), when `E-401` is checked as `damaged`, then it is eligible for `6500`.
- R11-d: Given household order `QB-1004` delivered on 2026-12-13 and today 2026-12-21 (day 8), when `H-301` is checked as `damaged`, then it is refused and the amount is `0`.
- R12-a: Given `QB-1001` and `F-102` with quantity 2 at Rs 260 and delivery fee Rs 150, when eligible, then the refund amount is `520`, not `670` and not `3020`.
- R13-a: Given `QB-1001` and `F-102` already refunded successfully, when checked again, then it is refused with amount `0`.
- R13-b: Given `QB-1001` and `F-102` already refunded, when `G-201` is checked, then `G-201` is still eligible for `2350`.
- R14-a: Given order `QB-1004` and `H-301` on day 8, when a refund is issued, then it fails, no refund appears in history and no refund number is consumed.
- R14-b: Given a refused issue for `QB-1004`/`H-301`, when `QB-1003`/`E-401`/`damaged` is issued, then it succeeds as `RF-0001` for `6500`; the next successful refund is `RF-0002`.
- R14-c: Given a successful refund, when history is listed, then it has refund ID, canonical order ID, canonical SKU, normalised reason and amount; the amount matches the item line only.
- R15-a: Given a summary of 1 character and valid category `other` and priority `low`, when a ticket is created, then it succeeds.
- R15-b: Given a summary of 200 characters, when a ticket is created, then it succeeds.
- R15-c: Given an empty summary or a 201-character summary, when a ticket is created, then it fails and no ticket number is consumed.
- R15-d: Given ticket order ID `qb1003`, when created, then the stored order ID is `QB-1003`; given `QB-9999` or `hello`, ticket creation fails.
- R16-a: Given category `delivery_problem` and priority `urgent`, when a ticket is created, then it succeeds.
- R16-b: Given category `complaint` and priority `normal`, when created, then it succeeds; invalid category `returns` or priority `medium` fails.
- R17-a: Given two successful tickets in one store, when listed, then their IDs are `T-0001` and `T-0002` in order.
- R17-b: Given one successful ticket and one refused ticket, when the next ticket succeeds, then its ID is `T-0002`.
- R18-a: Given two new stores, when a refund and a ticket are created in the first, then the first store lists them and the second store lists no refunds and no tickets.
- R18-b: Given two stores, when both first issue refunds, then each starts at `RF-0001`; when both create first tickets, then each starts at `T-0001`.

## 5. Edge cases
- Order IDs with surrounding whitespace, mixed capitals or a leading `#` normalise; extra digits, wrong prefixes or underscores are rejected.
- A delivery date in the future relative to today is not treated as an eligible delivered refund.
- A refund requested for a SKU that appears in the catalogue but not in the order is refused.
- Reason casing, extra spaces between words and dash/space variants are normalised; unrelated text is rejected.
- Phone masking covers dashes, spaces, no separators and the `+92` form; a 17-digit number must not be partly treated as a 16-digit card.
- Masking must leave non-personal text, order IDs, prices, dates and punctuation exactly as written.
- A failed refund or ticket attempt must leave existing history and the next ID unchanged.
- Refund list and ticket list results are independent snapshots; each caller cannot mutate another store's state.

## 6. Not included
- Real payments, SMS or WhatsApp integration.
- Saving tickets or refunds after the program closes.
- Editing or deleting orders, products, tickets or refunds.
- Customer-facing chat, AI model calls and log files (Features 2 and 3).
- Looking up orders by customer name or phone.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Is the delivery day counted as a used refund day? | No. It is day 0; fresh allows day 1 and everything else allows day 7. |
| Does the delivery fee form part of a refund? | Never. Only quantity multiplied by the item line price is refunded. |
| Are refund reasons allowed if they do not fit the category even inside the time limit? | No. Both the category matrix and the time limit must pass. |
| Can a ticket have no order ID? | Yes. If an order ID is supplied it must exist. |

## 8. Change log
- v1 (2026-12-21): first version for Feature 1.
