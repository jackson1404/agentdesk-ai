# Milestone 3 — Parallel shipment evidence and policy guidance

## Goal

A shipment question can return both verified operational evidence and safe next-step guidance without running those independent lookups sequentially. The LLM remains a response writer; it does not select tools, validate policy or authorize an action.

## Functional flow

```mermaid
flowchart TD
    Request["Validated shipment request"] --> Dispatch["Parallel coordinator"]
    Dispatch --> Shipment["Shipment evidence worker"]
    Dispatch --> Policy["Support policy worker"]
    Shipment --> Aggregate{"Typed Python aggregation"}
    Policy --> Aggregate
    Aggregate -->|"both resolved"| Draft["Grounded response draft"]
    Aggregate -->|"missing / error"| Review["Needs review; no model call"]
    Aggregate -->|"timeout"| Timeout["Timeout error; no model call"]
```

The shipment worker preserves the existing conditional logic: order data may resolve the delay directly, otherwise a shipped order checks the carrier and a processing order checks the warehouse. The policy worker reads `support_policies.json`. Both workers are read-only and start together under a shared deadline.

## Aggregation and safety

- Python validates `ShipmentEvidence` and `PolicyEvidence` independently.
- Both required results must be resolved before the response-drafting provider is called.
- Any required worker timeout produces `timeout_error` and `review_required=true`.
- A missing, malformed or failed policy produces `needs_review`; verified shipment facts can still be shown, but guidance is withheld.
- A missing shipment reason produces `needs_review`; policy text alone is not presented as an order-specific resolution.
- Ticket confirmation and SQLite writes remain in the sequential Milestone 2 workflow.

## Trace contract

Parallel events share `parallel_group=shipment_assistance`. Worker completion events include `worker` and `duration_ms`, allowing the Run Inspector to distinguish the shipment and policy branches. The trace then records deterministic aggregation and whether response drafting ran or was skipped.

## Manual UI checks

| Input | Expected result |
|---|---|
| `Why is ORD-1001 delayed and what can I do?` | Both workers resolve; response includes verified delay and policy guidance |
| `Why is ORD-1003 delayed?` | Warehouse evidence and policy resolve in parallel |
| `Why is ORD-1004 delayed?` | Shipment reason is insufficient; `needs_review`; drafting is skipped |
| `Where is my package?` | Clarification before dispatch; neither worker runs |

Open **Inspect this run** and verify that `Shipment evidence worker` and `Support policy worker` show the same parallel group in the structured response, followed by `Evidence aggregation`.

## Automated checks

Tests verify that workers rendezvous concurrently, a policy timeout fails closed, missing policy data cannot reach the model, worker exceptions are bounded, existing shipment behavior is preserved, frontend trace labels remain readable, and the production frontend build completes.

This milestone uses a two-thread coordinator because the current synthetic tool interfaces are synchronous. A production integration should also enforce timeouts in each HTTP/database client; cancelling a Python future cannot forcibly stop an already-running blocking call.
