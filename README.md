# AgentDesk AI — Unified AI Customer Support & Workflow Lab

**React + Vite (JavaScript), Python/FastAPI, Docker Compose, structured intent routing and synthetic business tools.**

> **Milestones 1–4.1: Routing, Prompt Chaining, Parallelization, Policy RAG and Orchestrator–Workers.** Shipment requests run independent evidence and support-policy workers in parallel. The policy worker supports category/ID lookup and hybrid Jina embeddings, PostgreSQL/pgvector, BM25, RRF and Jina reranking. Simple support-ticket requests still use sequential extraction, validation, drafting and explicit confirmation. Complex, multi-target, or policy requests use a validated dynamic task plan.

## Quick start: Docker

From the repository root, with Docker Desktop running:

```powershell
docker compose -f compose.dev.yaml up --build -d
```

- Chat: **http://localhost:5173**
- FastAPI docs: **http://localhost:8000/docs**
- API health: **http://localhost:8000/api/health**

Test end-to-end in **mock mode** (default) with:

- `Why is my order ORD-1001 delayed?` → shipment, order and carrier lookup, deterministic draft.
- `Why is ORD-1001 delayed and what can I do?` → parallel shipment evidence and synthetic support-policy lookup, then grounded aggregation.
- `Where is my package?` → discover demo purchases and ask for selection if ambiguous.
- `Where are my headphones and mouse? What is your refund policy?` → mixed orchestration with independent results and resumable selection.
- `Where is my latest order?` → resolve the latest order without an ID.
- `What is your warranty policy?` → standalone policy evidence, no order lookup.
- `My order ORD-1001 is delayed. Please create a support ticket.` → preview with Confirm & create / Cancel buttons; nothing is created until confirmation.
- `Please create a support ticket` → asks for an order ID and issue details.
- `Can I return ORD-1003?` → return-policy and verified status guidance only; no return/refund action or eligibility determination.
- `Why is ORD-1004 delayed?` → no verified reason, `needs_review` status only (no human-review queue).

See [Milestone 1 architecture and test guide](docs/milestone-1-chat.md) and [Milestone 2 ticket chaining guide](docs/milestone-2-tickets.md).

**Production-style local run:** stop dev with `docker compose -f compose.dev.yaml down`, then run `docker compose up --build -d` and open http://localhost:8080. Nginx serves React and proxies `/api` to the internal FastAPI container. See [Docker documentation](docs/docker.md).

## Model modes

In a private, root-level `.env` (never commit credentials):

```dotenv
LLM_MODE=mock
```

- `mock`: deterministic **rule-based** intent classification and draft template, with **no AI inference**. Used in tests.
- `hybrid`: Cloudflare Workers AI for **intent classification, ticket extraction, ticket subject drafting, and shipment response drafting**. The configured Azure OpenAI provider handles complex orchestration and response synthesis; evaluation remains planned. Only use Cloudflare with an eligible, authorized account.
- `azure`: routes **all active LLM tasks** to the configured authorized Azure deployment. May incur paid usage.
- `cloudflare`: routes both tasks to Cloudflare.

The verified Azure v1 adapter reads `OPENAI_BASE_URL`, `OPENAI_MODEL_NAME`, and `OPENAI_API_KEY` from the backend environment. Cloudflare uses `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, and `CLOUDFLARE_MODEL`. Keep credentials out of frontend files and Git history. Live Cloudflare integration still needs account-authorized acceptance testing. A provider failure does **not** silently escalate to Azure.

## What the app does

```text
React Chat
   -> POST /api/chat (validated JSON)
   -> Intent classifier: Python rules in mock mode, hosted LLM otherwise
   -> Strict Pydantic classification validation
   -> Python dispatcher
      -> shipment_investigation: shipment evidence + support policy in parallel -> validated aggregation
      -> support_ticket: extract -> discover/select order (if needed) -> validate -> draft -> confirm -> SQLite
      -> return_request: unavailable (no side effects)
      -> orchestration: validated dynamic task graph -> order resolution / shipment / policy / support
      -> general/unknown: information or clarification
   -> Verified evidence gate (shipment only)
   -> ModelRouter for response_draft or response_synthesis (if evidence sufficient)
   -> Structured chat response + execution trace
   -> Chat + Run Inspector
```

All data is synthetic. `review_required` is **a status flag, not a real human-approval queue**.

Milestone 2.1 adds product/date/order discovery, explicit purchased-item selection and order-independent general support tickets. See [functional design and manual UI tests](docs/milestone-2-1-order-discovery.md).

The frontend keeps an ephemeral conversation and optional last synthetic order ID **in memory within the current browser tab only**. Short-lived pending order selections, synthetic ticket drafts and confirmed tickets are persisted separately in a local SQLite database on the `ticket_data` Docker volume. Milestone 4 adds short-lived in-process continuation tokens for pending multi-target selections, not durable chat sessions. There is **no authenticated user context, durable chat history, or real customer service integration**. The ticket approval token is for this local demonstration only.

Milestone 2.2 separates semantic extraction (live model) from typed validation and deterministic purchase search. See [semantic extraction design and test inputs](docs/milestone-2-2-semantic-extraction.md). Milestone 3 adds bounded parallel shipment and policy workers without giving an LLM business authority; see [parallelization design and tests](docs/milestone-3-parallelization.md). Project-wide engineering guidelines are in [AGENTS.md](AGENTS.md).

Milestone 3.1 adds four versioned synthetic company policy documents, a Jina embedding adapter, a PostgreSQL/pgvector corpus, and an explicit ingestion command. See [Policy RAG setup and verification](docs/milestone-3-1-policy-rag.md). The default `POLICY_MODE=json` keeps offline demos working; use `POLICY_MODE=rag` after configuring Jina and ingesting the policies. Ticket records stay in SQLite. M4 uses the approved markdown policy corpus in explicit JSON/offline mode, and category-filtered hybrid policy retrieval in RAG mode (no silent fallback). M4.1 adds shared policy retrieval strategies, BM25, RRF, Jina reranking, diagnostics and a labeled benchmark. See [M4.1 hybrid RAG](docs/milestone-4-1-hybrid-rag.md). See [Milestone 4 design and verification](docs/milestone-4-orchestration.md).

## Project structure

```text
agentdesk-ai/
├── backend/
│   ├── agentdesk/
│   │   ├── api.py                   # /api/chat, /api/investigate, /api/health
│   │   ├── chat/
│   │   │   ├── schemas.py           # Chat and classifier contracts
│   │   │   ├── intent.py            # Intent classifier and mock rules
│   │   │   └── service.py           # Validated dispatch and trace
│   │   ├── llm/                     # ModelRouter, Azure, Cloudflare, mock
│   │   ├── orchestration/           # Dynamic plans, workers, scheduler, continuation
│   │   ├── tickets/                 # Extract, validate, draft, SQLite confirmation
│   │   ├── services/                # Existing shipment and support logic
│   │   └── tools/                   # Synthetic read-only business data
│   ├── data/                        # Orders, carriers, warehouses and support policy
│   ├── tests/
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── App.jsx                  # Unified Chat
│   │   └── features/                # ChatMessage, RunInspector
│   └── Dockerfile
├── compose.dev.yaml
├── compose.yaml
└── docs/
```

Existing `POST /api/investigate` remains for compatibility, but the primary interface now calls `POST /api/chat`.

## Test safely

```powershell
docker compose -f compose.dev.yaml exec backend python -m pytest -q
docker compose -f compose.dev.yaml exec frontend npm test
```

CI also builds the Vite frontend and both Docker images. Tests use fake or mock model providers and **never spend real-model quota**.

**Not production hardened:** the demo has no user authentication, rate limiting, external customer integration, real human review or persisted chat history. Ticket records are local synthetic demonstration data. See [security](SECURITY.md) and [roadmap](docs/roadmap.md).
