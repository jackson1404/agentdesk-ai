# AgentDesk AI — current implemented architecture

## Two deployable services

```mermaid
flowchart TD
    Browser["React unified chat in browser"] --> Front["Frontend: Vite dev server or Nginx"]
    Front -->|"POST /api/chat"| API["FastAPI backend"]
    API --> Validation["Pydantic ChatRequest"]
    Validation --> Classifier["Intent classifier"]
    Classifier --> Routing["ModelRouter: intent_classification"]
    Routing --> ClassifyProvider["Mock rules / authorized Cloudflare or Azure"]
    ClassifyProvider --> Strict["Strict IntentClassification validation"]
    Strict --> Dispatcher{"Python dispatcher"}
    Dispatcher -->|"shipment"| Parallel["Bounded parallel coordinator"]
    Parallel --> Shipment["Shipment evidence worker"]
    Parallel --> Policy["Support policy worker"]
    Dispatcher -->|"support_ticket"| Ticket["Extract → validate → draft ticket"]
    Ticket --> Approval{"Customer confirms?"}
    Approval -->|"yes"| Saved["Create synthetic SQLite ticket"]
    Approval -->|"no"| Declined["Cancel pending draft"]
    Dispatcher -->|"return"| Unavailable["Not implemented; no action"]
    Dispatcher -->|"unknown / general"| Clarify["Clarification or information"]
    Shipment --> Tools["Read-only order/carrier/warehouse tools"]
    Policy --> PolicyData["JSON fixture or Jina + pgvector policy retrieval"]
    Tools --> Gate{"Both required results verified?"}
    PolicyData --> Gate
    Gate -->|"yes"| Draft["ModelRouter: response_draft"]
    Gate -->|"no"| Review["Needs review status; no LLM draft"]
    Draft --> Result["ChatResponse + trace"]
    Review --> Result
    Saved --> Result
    Declined --> Result
    Unavailable --> Result
    Clarify --> Result
    Result --> Front
```

In the **development** Docker setup, Vite forwards `/api` to `backend:8000`; in **production-style local** mode, Nginx does the forwarding. FastAPI and model credentials remain in the backend container.

### Decision responsibilities

1. **Intent classification**: model decides `shipment_investigation`, `support_ticket`, `return_request`, `general`, or `unknown`. In `LLM_MODE=mock`, deterministic rules stand in for an LLM.
2. **Python dispatch**: Pydantic validates the classifier output. Python selects the shipment investigation or the ticket prompt chain. Unknown and low-confidence classifications stop safely.
3. **Parallel shipment assistance**: a bounded Python coordinator runs the existing shipment investigation and synthetic support-policy lookup as two independent, read-only workers.
4. **Deterministic aggregation**: Python validates both typed results. A timeout, exception, missing reason or invalid policy fails closed and skips the drafting model.
5. **Response drafting**: once both results are sufficient, `ModelRouter` routes `response_draft` to mock, Cloudflare or Azure depending on `LLM_MODE`. No agent chooses its own tools.

Milestone 3.1 adds an independent ingestion pipeline for the policy corpus. In RAG mode the policy worker embeds the question with Jina, searches active shipment chunks by cosine similarity, and includes validated passages and their source metadata in the existing aggregate. No extra drafting model call is required. Return, order and product documents are indexed for future use; those new policy routes are not enabled.

In hybrid mode, **intent classification**, **ticket information extraction**, **focused-worker ticket subject drafting**, and **shipment response drafting** go to Cloudflare. Future complex reasoning/orchestration/evaluation tasks are configured for Azure but are not yet executed.

### Failure and review semantics

- Missing order ID, multiple IDs, low classification confidence → `needs_clarification`, without business lookup.
- Classifier provider unavailable → `model_unavailable`; **no automatic paid fallback**.
- Unparseable or invalid classifier JSON → `needs_clarification`; **no dispatch**.
- Unimplemented return intent → `not_implemented`; no side effects.
- Ticket missing an order ID/issue details → `needs_clarification`.
- Ticket draft → `ticket_awaiting_confirmation` (only pending SQLite draft stored).
- Explicit ticket confirmation → `ticket_created`; atomic and idempotent SQLite write.
- Cancel → `ticket_cancelled`; expired or cancelled drafts cannot be confirmed.
- Shipment lookup timeout → `timeout_error`, `review_required=true`; no LLM draft.
- Support-policy worker timeout → `timeout_error`, `review_required=true`; verified shipment facts may be returned, but no policy guidance is invented.
- Missing or invalid support policy → `needs_review`; no LLM draft.
- Missing verified shipment reason → `needs_review`; no LLM draft.
- Draft provider failure after verified evidence → `model_unavailable`; grounded deterministic fallback.

`review_required` is only a response flag. There is no persisted task, notification, approval UI, or resume action yet.

### Observability and conversation limitations

The response includes request ID, validated intent, provider names, evidence and a structured trace recording classification, parallel worker identity and duration, aggregation, tools and drafting. No WebSockets, SSE, durable chat history, multi-user sessions, model evaluation or token/cost tracking are implemented yet. React keeps local conversation state and a synthetic order context for a follow-up; this is **not** authorization or persistent memory.

The next milestones add orchestrator–worker planning, evaluation and eventually a controlled autonomous agent. See [Milestone 2](milestone-2-tickets.md) for ticket approval and storage, [Milestone 3](milestone-3-parallelization.md) for the parallel workflow, and the [roadmap](roadmap.md).
