# AgentDesk AI — Unified AI Customer Support & Workflow Lab

**React + Vite (JavaScript), Python/FastAPI, Docker Compose, structured intent routing and synthetic business tools.**

> **Product Milestone 1: Unified Chat + Intent Routing.** The chat UI, strict intent classification contract, deterministic workflow dispatch, shipment investigation and Run Inspector are implemented. Other workflows are roadmap items, not active agents.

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
- `Where is my package?` → clarification (order ID missing), no business tool calls.
- `Please create a support ticket` → classified correctly, but the feature is not implemented yet.
- `Can I return ORD-1003?` → classified correctly, but no return or refund action is performed.
- `Why is ORD-1004 delayed?` → no verified reason, `needs_review` status only (no human-review queue).

See [Milestone 1 architecture and test guide](docs/milestone-1-chat.md).

**Production-style local run:** stop dev with `docker compose -f compose.dev.yaml down`, then run `docker compose up --build -d` and open http://localhost:8080. Nginx serves React and proxies `/api` to the internal FastAPI container. See [Docker documentation](docs/docker.md).

## Model modes

In a private, root-level `.env` (never commit credentials):

```dotenv
LLM_MODE=mock
```

- `mock`: deterministic **rule-based** intent classification and draft template, with **no AI inference**. Used in tests.
- `hybrid`: Cloudflare Workers AI for **intent classification and response drafting**. The configured Azure OpenAI provider is reserved for future complex tasks (orchestration/evaluation), which are **not yet invoked**. Only use Cloudflare with an eligible, authorized account.
- `azure`: routes **both currently active tasks** to the configured authorized Azure deployment. May incur paid usage.
- `cloudflare`: routes both tasks to Cloudflare.

The verified Azure v1 adapter reads `OPENAI_BASE_URL`, `OPENAI_MODEL_NAME`, and `OPENAI_API_KEY` from the backend environment. Cloudflare uses `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, and `CLOUDFLARE_MODEL`. Keep credentials out of frontend files and Git history. Live Cloudflare integration still needs account-authorized acceptance testing. A provider failure does **not** silently escalate to Azure.

## What the app does

```text
React Chat
   -> POST /api/chat (validated JSON)
   -> Intent classifier: Python rules in mock mode, hosted LLM otherwise
   -> Strict Pydantic classification validation
   -> Python dispatcher
      -> shipment_investigation: existing deterministic shipment lookup
      -> support_ticket/return_request: unavailable (no side effects)
      -> general/unknown: information or clarification
   -> Verified evidence gate (shipment only)
   -> ModelRouter for response_draft (if evidence sufficient)
   -> Structured chat response + execution trace
   -> Chat + Run Inspector
```

All data is synthetic. `review_required` is **a status flag, not a real human-approval queue**.

The frontend keeps an ephemeral conversation and an optional last synthetic order ID **in memory within the current browser tab only**. There is no database, durable conversation storage or authenticated user context. Only one order is handled per request.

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
│   │   ├── services/                # Existing shipment and support logic
│   │   └── tools/                   # Synthetic read-only business data
│   ├── data/                        # Orders, carriers and warehouses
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

**Not production hardened:** the demo has no user authentication, rate limiting, external customer integration, real human review or persisted history. See [security](SECURITY.md) and [roadmap](docs/roadmap.md).
