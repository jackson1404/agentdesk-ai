# AgentDesk AI architecture — React/Vite and FastAPI

```mermaid
flowchart TD
    UI[React + Vite JavaScript] -->|POST /api/investigate| API[FastAPI + Pydantic]
    API --> Service[Support service]
    Service --> Workflow[Deterministic shipment workflow]
    Workflow --> Order[Order JSON lookup]
    Order --> Decision{Verified reason known?}
    Decision -->|Yes| Evidence[Verified evidence]
    Decision -->|No: shipped| Carrier[Carrier JSON lookup]
    Decision -->|No: processing| Warehouse[Warehouse JSON lookup]
    Decision -->|No: unknown stage| Review[Needs human review]
    Carrier --> Evidence
    Warehouse --> Evidence
    Evidence --> Gate{Reason verified?}
    Gate -->|No or timeout| Review
    Gate -->|Yes| Router[Shared model router]
    Router --> Mock[Mock or optional authorized hosted model]
    Mock --> Draft[Support draft]
    Review --> UI
    Draft --> UI
```

The current shipment workflow is **not autonomous**: Python selects the lookup. Model routing selects providers, **not customer intent handlers**. Future milestones add a separate customer-intent classifier, prompt chaining, parallel analyses, orchestrator–workers, evaluator–optimizer and bounded autonomous agents.

## Security boundary

The browser calls the FastAPI service at `/api`. Hosted LLM credentials are **server-side only**, and the Vite proxy is development-only. CORS is configured for known local origins. No real user identity, customer account or write-operation API is present; the app uses only synthetic data. Real deployment requires authentication, user-scoped authorization, abuse controls and a hosted backend.

## Responsibilities

- **React + JavaScript**: inputs, status presentation, tool trace, errors.
- **FastAPI**: HTTP requests, Pydantic input validation, CORS.
- **Python workflow**: domain rules, early return, timeout and evidence checks.
- **Synthetic tools**: read-only JSON lookups.
- **LLM providers/router**: optional draft generation using appropriate authorized inference accounts.
- **Tests**: deterministic workflow, REST API and frontend utilities plus production build.
