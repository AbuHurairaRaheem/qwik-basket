# Spec: Support chat agent and logs

- Feature: 02 Support chat agent and logs (R24 to R29, L1 to L8)
- Status: Checked

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket staff need a terminal chat that can answer order, product, refund and ticket questions using the store's own data instead of guesses. Every chat and tool call must leave a privacy-safe, machine-readable audit trail that staff can summarise.

## 2. User stories
- As QuickBasket staff, I want to ask about orders, products and refunds in one chat so that I can help a customer without switching systems.
- As a customer, I want the assistant to remember what I already said in this chat so that I do not repeat order details.
- As a QuickBasket manager, I want one line per event with personal data hidden so that I can audit chats and count actions safely.
- As a QuickBasket staff member, I want a summary and recent log lines in the terminal so that I can review what happened quickly.

## 3. Rules
- R24: The copilot exposes exactly five tools with the agreed names and inputs: `get_order`, `find_products`, `check_refund`, `issue_refund` and `create_ticket`. Each tool uses the matching store operation and returns its result to the model as text. `issue_refund` needs staff approval (G8).
- R25: The instructions include the store policies and behaviour rules: use tools for every order fact and never invent one; check a refund before promising it; reply in the customer's language (English, Urdu or Roman Urdu); talk only about QuickBasket; create a ticket when the assistant cannot solve the problem.
- R26: The agent remembers earlier messages in the same chat. Different chat IDs share no conversation history. Starting a new chat discards the old thread from the active conversation.
- R27: Staff chat runs in the terminal. While the agent works, tool steps are shown. The final reply appears only after all safety checks have finished. `new` starts a new chat and `exit` stops.
- R28: If a tool raises an error, the chat continues: the model receives a safe error message, the reply apologises and offers a ticket, and the tool failure is logged without crashing.
- R29: The model is chosen from the `MODEL` and key settings, never hard-coded in agent, tool, store, log or CLI logic.
- L1: All events go to one JSON Lines file, one JSON object per line.
- L2: Every log line contains `time` in ISO text, `level` (`INFO`, `WARNING` or `ERROR`), `event`, and `thread_id` when there is a chat.
- L3: Supported events and levels:
  - `message_in` (INFO): customer message arrives; includes masked `text` and `chars`.
  - `message_out` (INFO): copilot reply, including the blocked reply; includes masked `text`.
  - `tool_call` (INFO): a tool runs; includes `tool`, masked `args`, `ok` and `ms`.
  - `approval` (INFO): staff decision; includes `tool`, `decision` and `reason`.
  - `guardrail_blocked` (WARNING): message blocked; includes `rule` and masked `text`.
  - `prompt_leak_blocked` (WARNING): reply blocked.
  - `chat_flagged` (WARNING): third block in a chat; includes `ticket_id`.
  - `error` (ERROR): something breaks; includes `where` and `error`.
- L4: Personal data in every line is replaced with the R5 labels, including inside nested dictionaries and lists. API keys are never logged. Message text is cut to at most 500 characters, and blocked-message text to at most 200 characters.
- L5: Every tool call line shows the tool, its arguments, whether it succeeded and how long it took in milliseconds.
- L6: Staff approval decisions are logged as `approval` with `approve`, `reject` or `auto` and a reason.
- L7: A summary reports exact counts: messages in, messages out, tool calls, tool errors (tool calls with `ok` false), blocked messages (both blocked kinds), approved refunds, rejected refunds and error-level lines. A missing file gives all zeros.
- L8: Staff can print the summary and the last N log lines in a readable form from the terminal.

## 4. Acceptance criteria
- R24-a: Given a freshly built agent, when the model binds its tools, then the five tool names are exactly `get_order`, `find_products`, `check_refund`, `issue_refund` and `create_ticket`.
- R24-b: Given the model asks for `get_order` with `qb1001`, when the tool runs, then the model receives the order with customer `Ayesha Siddiqui`, masked phone and total `3020`.
- R24-c: Given the model asks for `find_products` with `rice`, then the model receives the matching Basmati rice product.
- R24-d: Given the model asks for `check_refund` for `QB-1001`/`F-102`/`damaged`, then the model receives eligible true and amount `520`.
- R24-e: Given the model asks for `issue_refund` when approval is enabled, then staff must decide before any refund is issued.
- R24-f: Given the model asks for `create_ticket`, then the model receives the ticket result from the store.
- R25-a: Given the agent is built, when the first model request is inspected, then the system instructions contain the supplied policies and the required behaviour topics.
- R26-a: Given a message `alpha` and reply `first` in chat A, when chat A receives `beta`, then the model sees both `alpha`, `first` and `beta`.
- R26-b: Given chat B is a different thread ID on the same agent, when it starts, then its model request contains none of chat A's messages.
- R27-a: Given a chat with one tool call, when it runs, then the tool step is observable before the final reply is printed.
- R28-a: Given `store.get_order` raises `RuntimeError`, when the model calls `get_order` and then apologises, then the run completes with the apology, the model was called again, and logs contain a failed tool call and one error event.
- L1-a: Given a log call, when it completes, then the file contains one extra valid JSON object line.
- L2-a: Given a log call with a thread ID, when the line is parsed, then it has an ISO `time`, `level`, `event` and the same `thread_id`.
- L3-a: Given each supported event, when logged at its documented level, then those keys are stored.
- L4-a: Given a log call whose text and nested fields contain phone, CNIC, email and card data, when written, then no raw value appears and the R5 labels appear instead.
- L4-b: Given a message over 500 characters, when logged as message text, then stored `text` is at most 500 characters; given blocked text over 200, then at most 200.
- L5-a: Given one successful and one failing tool call, when logged, then their tool call lines have the tool name, masked arguments, `ok` true/false and numeric `ms`.
- L6-a: Given staff approve or reject a refund, then an `approval` line is stored with tool `issue_refund`, the decision and the reason.
- L7-a: Given a mix of events in a temporary log, when summarised, then all eight counts match and the dictionary has exactly those eight keys.
- L7-b: Given a missing log path, when summarised, then all eight counts are zero.
- L8-a: Given a log file with events, when `logs` runs, then the summary is printed; when `logs --last 2` runs, then only the last two events are shown in readable form.

## 5. Edge cases
- Log folders are created on the first write.
- Blank or malformed log lines are skipped when summarising rather than crashing.
- A non-chat log event may omit `thread_id`; lines written during agent execution always include it.
- Tool failures expose only a safe message, not arbitrary internal exception text or personal data.
- Two agents built from the same store use separate checkpointers and separate middleware state.
- CLI log commands work when no log file exists yet.
- `new` and `exit` are recognised in the chat loop; normal messages are passed through unchanged.

## 6. Not included
- Input blocking, prompt-leak blocking, chat flagging tickets, PII masking before/after the model, approval enforcement and call limits; these form Feature 3 (G1 to G12).
- Real payment, SMS or WhatsApp connections.
- Ticket triage and bonus features.
- Persistent storage after the program exits.
- Live token-by-token streaming of the answer; the reply must be complete before display.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Are logs shared between chats? | One log file holds all chats; each line identifies its chat with `thread_id`. |
| Does a blocked message count as messages in and out? | Yes. The incoming message and the blocked reply are logged as message in and message out. |
| When is a tool call an error? | When the tool did not run successfully, such as raising an exception; business refusals returned as normal results are still tool calls. |
| Can the final answer stream word by word? | No. Tool steps may show while working, but the reply appears after safety checks. |

## 8. Change log
- v1 (2026-12-21): first version for Feature 2.
