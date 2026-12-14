# Milestone 1 — Unified Chat + Intent Routing

## Goal

A customer can type naturally into a **single Chat page**. The backend classifies the intent, validates the output and dispatches only to an available workflow. The user can open a **Run Inspector** for each response.

## Actual flow

```text
React textarea → POST /api/chat {message, context_order_id?}
  → ChatRequest (Pydantic validation)
  → classify_intent()
     ├─ mock: deterministic Python keywords (no inference)
     └─ hybrid: ModelRouter("intent_classification") → Cloudflare
  → IntentClassification {intent, order_id, confidence}
  → Python validates task, threshold, and literal order IDs
  → dispatch
     ├─ shipment_investigation → existing answer_shipment()
     │   → order lookup → optional carrier/warehouse → evidence gate
     │   → response_draft provider only when verified
     ├─ support_ticket/return_request → not_implemented
     └─ general/unknown → help or clarification
  → ChatResponse {request_id, status, intent, answer, trace, evidence?}
  → React conversation + inspector
```

### Run the demo

```powershell
docker compose -f compose.dev.yaml up --build -d
```

Open http://localhost:5173, try:

| Message | Expected status | Notes |
|---|---|---|
| `Why is ORD-1001 delayed?` | `draft_ready` | Order → carrier → verified draft |
| `Where is my package?` | `needs_clarification` | Ask for ID; no tools |
| `Why is ORD-1003 delayed?` | `draft_ready` | Order → warehouse |
| `Where is ORD-1004?` | `needs_review` | No verified reason; no draft LLM |
| `Please create a ticket` | `not_implemented` | Correct routing, no ticket created |
| `Can I return ORD-1001?` | `not_implemented` | No return actions |
| `hello` | `draft_ready` | Deterministic help response |

No real customer data is used.

### API request and response

```json
{
  "message": "Why is ORD-1001 delayed?",
  "context_order_id": null
}
```

An example **mock-mode** result (request ID varies):

```json
{
  "request_id": "generated-uuid",
  "status": "draft_ready",
  "intent": "shipment_investigation",
  "order_id": "ORD-1001",
  "classification_provider": "mock",
  "draft_provider": "mock",
  "is_ai_draft": false,
  "review_required": false,
  "answer": "Order ORD-1001 is delayed due to Distribution center delay. This information comes from the carrier record.",
  "evidence": {
    "status": "resolved",
    "order_id": "ORD-1001",
    "delay_reason": "Distribution center delay",
    "source": "carrier",
    "review_required": false,
    "reason_code": null,
    "tool_trace": ["order_lookup", "carrier_lookup"]
  },
  "trace": [
    {"stage": "request_validation", "outcome": "success", "detail": "Message accepted", "provider": null},
    {"stage": "intent_classification", "outcome": "success", "detail": "Intent: shipment_investigation; confidence: 1.00", "provider": "mock"},
    {"stage": "workflow_dispatch", "outcome": "success", "detail": "Shipment workflow selected", "provider": null},
    {"stage": "order_lookup", "outcome": "success", "detail": "Shipment business tool result", "provider": null},
    {"stage": "carrier_lookup", "outcome": "success", "detail": "Shipment business tool result", "provider": null},
    {"stage": "response_draft", "outcome": "success", "detail": "Response drafted from verified evidence", "provider": "mock"}
  ]
}
```

### Real inference

In the private root `.env`, set `LLM_MODE=hybrid` to route classification and drafting to Cloudflare (only when the account is eligible and permission is confirmed). Future orchestration/evaluation tasks are routed to Azure. The current application does not auto-escalate to Azure, and there is no live Cloudflare acceptance-test claim.

For authorized Azure-only development, `LLM_MODE=azure` sends both active LLM tasks to Azure, using the verified `OPENAI_*` contract. This may incur paid usage. `mock` is always available for reproducible development and CI.

Changing `.env` requires `docker compose -f compose.dev.yaml up -d --force-recreate`.

### Test boundaries

- Strict classifier JSON schema: only known intents, optional valid order ID, bounded confidence.
- Model-supplied order IDs must literally appear in the user message or existing synthetic order context; hallucinated IDs do not trigger tools.
- Unknown/low-confidence classifier outputs require clarification; no speculative dispatch.
- Current conversation is **in-memory only in React**; no server history, persistence or durable review tickets.
- No tool autonomy; routing is a single model decision followed by deterministic Python execution.
- Unit tests use mock/fake providers, not billed model calls.

Run:

```powershell
docker compose -f compose.dev.yaml exec backend python -m pytest -q
docker compose -f compose.dev.yaml exec frontend npm test
```
