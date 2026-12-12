# AgentDesk AI — current architecture

## Deployable service boundary

```mermaid
flowchart LR
  Browser["Customer browser"] -->|"HTTP localhost:8080"| Nginx["Frontend container: Nginx + React build"]
  Nginx -->|"proxy /api/*"| API["Backend container: FastAPI"]
  API --> Support["Support service"]
  Support --> Shipment["Deterministic shipment workflow"]
  Shipment --> Tools["Read-only JSON tools"]
  Tools --> Shipment
  Shipment -->|"verified evidence"| Router["LLM provider router"]
  Router --> Mock["Mock / optional authorized hosted model"]
  Mock --> Support
  Support --> API
  API --> Nginx
  Nginx --> Browser
```

The two containers are **frontend** and **backend**. Python modules and future agents run inside the backend process, not necessarily as separate Docker services.

### Current customer request path

1. React sends `POST /api/investigate` with order ID and question.
2. FastAPI uses a Pydantic request schema and invokes `answer_shipment()`.
3. Python calls order tool first. If the order has a verified delay reason, early-return without carrier or warehouse calls.
4. If status is `shipped`, call carrier; if `processing`, call warehouse; otherwise return `needs_review`.
5. On `TimeoutError`, return `timeout_error`, mark review required and **do not call the LLM**.
6. When evidence is verified, `ModelRouter` selects the provider. In default mode, the MockProvider uses a deterministic text template, **not AI inference**.
7. API returns `ShipmentAnswer` with trace, status and evidence; React displays all three.

## Development vs. production-style Compose

- **Development:** `compose.dev.yaml`, Vite on host port 5173, FastAPI on host port 8000, live source mounts and hot reload. Browser uses Vite `/api` proxy; Vite's Node process connects to the backend Docker service.
- **Production-style local:** `compose.yaml`, multi-stage build to static React assets, Nginx front door at localhost:8080, internal FastAPI service, healthcheck and non-root backend.

There is **no WebSocket connection today**. Current traffic is ordinary HTTP request/response. WebSockets or SSE may be considered later if streaming agent events materially helps the UX.

## Future AI workflow architecture (planned, NOT implemented)

```mermaid
flowchart TD
  API["FastAPI request"] --> Intent["Intent router: schema validated"]
  Intent -->|"shipment"| Shipment["Shipment baseline / future bounded agent"]
  Intent -->|"support ticket"| Chain["Extract → validate → draft"]
  Intent -->|"return"| Parallel["Parallel eligibility checks"]
  Intent -->|"incident"| Orchestrator["Orchestrator → focused workers"]
  Shipment --> Gate["Structured result gate"]
  Chain --> Gate
  Parallel --> Gate
  Orchestrator --> Gate
  Gate --> Evaluator["Evaluator → optional bounded revision"]
  Gate --> Review["Human review when timeout/unknown"]
  Evaluator --> API
  Review --> API
```

The **hybrid LLM routing design** is provider-independent and deterministic: lightweight tasks may go to an eligible free hosted model, while approved complex reasoning may use Azure. Real production deployment additionally needs auth, structured tool-call permissions, persistence, policy gates, retries, audit logs, evaluation datasets, tracing, concurrency limits and cost budgets.
