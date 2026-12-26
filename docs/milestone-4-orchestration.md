# Milestone 4 — Orchestrator–Workers

## Scope and relationship to the six patterns

The single-intent router remains the entry point. Simple ticket requests use M2 prompt chaining;
single identified delay investigations use M3's fixed parallel evidence/policy workflow.
Complex, multi-order, no-ID tracking and policy requests select the new M4 path.
M5 evaluator–optimizer and M6 autonomous agents remain planned independently. No LangGraph
dependency is introduced. Existing compatibility investigation endpoint is unchanged.

```mermaid
flowchart TD
  Chat[React chat] --> API[FastAPI validation]
  API --> Action{Explicit ticket action or pending selection?}
  Action -->|Confirm or cancel| Gate[Deterministic ticket confirmation]
  Action -->|Orchestration selection| Resume[Validate token and selected purchase]
  Action -->|Normal message| Router[Intent routing M1]
  Router -->|Single ticket| Chain[Prompt chaining M2]
  Router -->|Known order delay| Parallel[Fixed parallel M3]
  Router -->|Complex / policy / no ID| Plan[Orchestrator LLM M4]
  Plan --> Validate[Typed task graph and grounding validation]
  Validate --> Executor[Dependency-aware worker executor]
  Resume --> Executor
  Executor --> Lookup[Order lookup M2.1]
  Lookup --> Shipment[Shipment evidence M3]
  Lookup --> Support[Support draft M2]
  Executor --> Knowledge[Policy retrieval M3.1]
  Executor --> General[Order-independent support draft]
  Shipment --> Aggregate[Partial result aggregation]
  Support --> Aggregate
  Knowledge --> Aggregate
  General --> Aggregate
  Aggregate --> Synthesis[Grounded response synthesis]
  Chain --> Response[Chat and Run Inspector]
  Parallel --> Response
  Synthesis --> Response
  Gate --> Response
```

## Execution contracts and safety

- The planner proposes a bounded list of at most 12 discriminated tasks. Each names a
  verbatim evidence span. Lookup IDs, products and date evidence must be grounded in
  that span. Python validates unique task IDs, allowed task kinds, lookup references,
  and item scope for ticket drafts. The typed dependency graph can only point from a
  consumer to a lookup, so dependency cycles cannot be expressed.
- The order lookup uses the existing demo-customer-scoped discovery engine, including
  literal IDs, products, purchase dates and latest references. A missing ID is not a
  failure by itself. A single order match resolves automatically; ambiguous results
  are exposed as selections; explicitly requested all-order listings are bounded.
- The registry runs ready read-only tasks with a maximum of four concurrent threads
  and a shared 12-second read deadline. Dependent tasks wait for verified lookups.
  A branch failure cannot block independent policy or shipment results. Blocking
  reads may finish in the background after coordinator timeout; real clients must
  enforce their own deadlines. Drafting runs separately using existing provider
  and SQLite timeouts to avoid asynchronous draft writes after a read timeout.
- A continuation token (30-minute TTL, at most 128 in-process runs) is single-use
  once a valid selection is made. The next execution retains completed results and
  reruns only previously blocked tasks. Candidates are rechecked against demo
  ownership. The UI supports selection cards and simple unambiguous textual replies
  such as an order ID or a product name; ambiguous replies do not consume the token.
- Support uses the existing ticket extraction and draft stage. Drafts are not open
  tickets. Each draft has its own confirmation/cancellation control. The existing
  deterministic ticket action gate creates an idempotent synthetic ticket only on
  explicit confirmation. M4 never executes real returns/refunds or determines eligibility.
- The policy worker reads approved versioned policy sections in explicit offline
  JSON mode. RAG mode reuses Jina/pgvector retrieval filtered by shipment, return,
  order or product category. Missing/failed RAG evidence is not replaced by JSON.
- Hybrid mode: Cloudflare classifier and focused extraction/draft; Azure planner
  and synthesis. The synthesizer receives successful shipment/policy evidence only,
  cannot hide unresolved branches, and falls back to the exact verified summaries
  on provider failure or invented order IDs. Model output remains a draft; semantic
  correctness/evaluation is a future M5 responsibility.
- Mock mode is deterministic English fixture behavior, not model inference. It
  exercises common examples without API quota. Live planning is not English keyword gated.

## Manual checks (synthetic demo)

| Message | Expected |
|---|---|
| Why is my order ORD-1001 delayed? | M3 fixed parallel path preserved |
| My Sony headphones are broken. Please create a support ticket. | M2 selection + draft chain preserved |
| Where is my mouse? What is your refund policy? | M4 one order and policy |
| Where are my headphones and mouse? What is your refund policy? | Mouse and policy complete; headphones selection; resume only blocked shipment |
| Where are my laptop and phone? What is your warranty policy? | Laptop/policy results; no phone match, no invented ID |
| Where is my latest order? | Latest demo order without ID |
| Show me all my recent orders. | Bounded list of demo orders |
| What is your warranty policy? | Policy only, no order lookup |
| My mouse is broken and my laptop is damaged. What is your return policy? | Two independent ticket drafts; each must be confirmed |
| I cannot log in. What is your warranty policy? | Order-independent support draft + policy |

The synthetic catalog has headphones, mouse, monitor, laptop and dock, not a phone.
The browser may carry the last single order ID as a continuity hint; it is not authorization.

## Verification and limits

Backend tests cover M1–M3.1 regressions, plan rejection, mixed and multiple targets,
missing IDs, unknown products, customer ownership, partial resume and replay rejection,
ticket confirmation, fake-provider routing, RAG failure, and timeout isolation.
Frontend unit tests cover continuation payloads and readable trace/status labels.
No live Azure, Cloudflare or Jina calls, actual pgvector integration, browser interaction
or Docker run were performed for this milestone in the coding workspace. The pgvector
integration test requires a dedicated database and CI can run it separately.

The demo is not production authentication: continuation state is process-local, lost on
restart, expires and is not shared across replicas. No durable conversation history,
real customer identities, real ticket integrations, or autonomous refunds exist.
The mock planner is a test fixture with limited grammar; broaden semantic acceptance
with live-provider evaluation. Correctness of natural language plans and synthesis
cannot be guaranteed by schema validation alone. M5 should add structured evaluations.
