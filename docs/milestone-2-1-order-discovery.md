# Milestone 2.1 — Customer support order discovery

> Historical milestone design. Live extraction and purchase reference handling are superseded by [Milestone 2.2](milestone-2-2-semantic-extraction.md).

Scope: extend the existing support ticket prompt chain. No full conversation memory,
authentication, general support knowledge resolution, ticket assignment, real payments
or return execution. Shipment investigation remains unchanged.

```mermaid
flowchart TD
    A[Customer complaint] --> B[Intent classification]
    B --> C[Extract issue, product, order ID and purchase period]
    C --> D{Order-related?}
    D -->|No| H[Validate general issue]
    D -->|Yes| E[Search demo customer purchases]
    E -->|No match| F[Ask for corrected details]
    E -->|Exact single item by ID| H
    E -->|Other matches| G[Customer selects order item]
    G --> H
    H --> I[LLM drafts subject]
    I --> J[SQLite pending draft]
    J --> K{Customer confirmation}
    K -->|Confirm| L[SQLite open ticket]
    K -->|Cancel| M[Cancel draft]
```

## UI acceptance examples

In a fresh chat, try the following in mock mode, then with authorized hybrid mode:

| Message | Expected behavior |
| --- | --- |
| My Sony headphones are broken. Please create a ticket. | Two purchase options; no draft before selection |
| My Logitech mouse is broken. Create a ticket. | One matching purchase option |
| My Sony headphones from last week are broken. Create a ticket. | Filter purchases by previous calendar week |
| My latest order has a missing item. Create a ticket. | Select the affected item in the latest order |
| My parcel is delayed. Create a ticket. | List recent demo purchases |
| My order ORD-1001 is delayed. Create a ticket. | Direct draft for the uniquely identified order item |
| I cannot log into my account. Create a ticket. | General draft; order and item are null |
| My toaster is broken. Create a ticket. | Mock recognizes this simple phrase; no match, clarification |
| Why is my order ORD-1001 delayed? | Original shipment workflow |

Purchase dates are synthetic and roll relative to the backend's current calendar date.
Supported periods are ISO YYYY-MM-DD, today, yesterday, last/this calendar week,
and last/past N days. Product search uses normalized exact/partial names and aliases.
Mock extraction uses limited rules, not general natural-language understanding. For
unrecognized phrasing, clarify or select from the actual purchase list. Hybrid mode
uses the model for extraction; ungrounded names/dates are rejected. No fuzzy semantic
matching or arbitrary date interpretation is promised.

## API and persistence

The initial POST /api/chat may return `ticket_awaiting_order_selection` with
`order_selection.selection_id` and verified purchased-item candidates. The UI calls
POST /api/chat with that ID and `selected_item_id` (and a display message).
The backend consumes the short-lived selection atomically, rechecks the trusted
synthetic customer and item, and generates a subject from the original stored complaint.
Selection replay or expiration requires starting a new request; if drafting fails
after selection, repeat the original request. Model inference is not used to authorize
selection or ticket creation. Confirmation remains explicit and idempotent.

SQLite adds `pending_order_selections` (30 minute TTL, consumed after selection;
expired entries cleaned when new selections are saved). Both existing ticket tables
gain nullable `order_id`, `item_id` and `product_name`. The transactional migration
preserves existing records including confirmed draft references. General support
tickets use SQL NULL, not a fake order. The original complaint is preserved verbatim.
No chat history or general-purpose conversation state is persisted.

```powershell
docker compose -f compose.dev.yaml exec backend python -m pytest -q
docker compose -f compose.dev.yaml exec frontend npm test
```

The demo uses a single server-defined synthetic customer, not real identity or access
control; selection and draft IDs are opaque capabilities. Do not put actual customer
data in this prototype. Real hosted inference and manual browser acceptance are
separate from mock and fake-provider tests.
