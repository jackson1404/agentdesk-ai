# Milestone 2.2 — Semantic extraction and structured order discovery

M2.1 used a hybrid LLM extraction prompt but subsequently required literal
English keyword/phrase matches for complaints and purchase dates. M2.2 moves
language interpretation into the existing information_extraction task.

```mermaid
flowchart TD
    A[Customer message] --> B[LLM classifies intent]
    B --> C[LLM extracts typed complaint and purchase reference]
    C --> D[Python validates schema and quoted evidence]
    D -->|Invalid or ambiguous| E[Ask for corrected details]
    D -->|Order-related| F[Python resolves dates and searches scoped purchases]
    D -->|General complaint| H[Draft subject]
    F -->|No matching records| E
    F -->|Inferred purchase or multiple items| G[Customer selects purchase]
    F -->|Explicit ID or existing hint and single item| H
    G --> H
    H --> I[Pending SQLite draft]
    I --> J{Explicit customer confirmation}
    J -->|Confirm| K[Create ticket]
    J -->|Cancel| L[Cancel draft]
```

## Code responsibilities

- `tickets/extraction.py`: extraction prompt, LLM routing, mock-only regex rules.
- `llm/structured.py`: reusable strict JSON-object decoder used by the intent and
  ticket model boundaries; rejects invalid shapes, duplicate keys and extra
  fields where forbidden by schema.
- `tickets/schemas.py`: typed complaint and purchase-reference contract.
- `tickets/validation.py`: check literal issue/product/time evidence, explicit IDs,
  order-related consistency and build a search request. This checks provenance,
  not whether an LLM understood the semantics correctly.
- `tickets/discovery.py`: deterministic dates, customer scoping, product aliases,
  order lookup and tie handling. No natural-language phrase matching in live mode.
- `tickets/service.py`: orchestration, trace, drafting and explicit approval.

The LLM sees the backend reference date. Python resolves relative dates, bounded
integer offsets and weekdays, rejects future/reversed/overly old date ranges,
and queries real synthetic records. `latest_order` means newest order overall;
`latest_matching` means newest purchase of a specified product; all same-day ties
are retained. An inferred purchase still requires explicit item selection.
Ambiguous or unsupported timing is represented by `ambiguous`, not a guessed date.
The quoted timing must describe the purchase, not the date of the malfunction;
this distinction is semantic and can still be wrong. The customer reviews
selected purchase dates and the final draft. No extra LLM call or paid fallback.

## UI acceptance examples (hybrid mode)

The fixtures roll relative to the backend date. With authorized inference,
try each example in a new chat. Expected behavior, not a claim about live accuracy:

| Request | Expected |
|---|---|
| The headphones I just bought stopped producing sound. Please open a ticket. | ORD-1003 (latest matching headphones) |
| My headphones purchased five days ago stopped producing sound. Raise a ticket. | ORD-1003 |
| My headphones stopped producing sound yesterday. Make a ticket. | Both headphone purchases; yesterday describes the issue |
| The headphones in my newest order stopped producing sound. Create a ticket. | No match (latest overall order is laptop/dock) |
| Every time I open settings it spins forever. Please create a ticket. | General support without order |
| Please open a ticket for ORD-1001. | Clarification: no issue described |

Existing mock mode remains a limited deterministic fixture; do not expect it
to understand all paraphrases. Tests use fake hosted responses to verify the
workflow and contract, not model language comprehension. Live provider acceptance
and model accuracy measurements are separate. There is no new database schema,
and previous pending selections retain their reduced category/summary context.
No full conversation management, authentication, or parallelization was added.
