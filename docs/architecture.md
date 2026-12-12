# Architecture: AgentDesk AI (M1)

```mermaid
flowchart TD
  A[Streamlit customer UI] --> B[Shipment support service]
  B --> C[Deterministic investigation]
  C --> D[Order lookup]
  D --> E{Verified reason?}
  E -->|Yes| F[Verified evidence]
  E -->|No, shipped| G[Carrier lookup]
  E -->|No, processing| H[Warehouse lookup]
  E -->|Unknown status| I[Human review]
  G --> F
  H --> F
  F --> J{Sufficient evidence?}
  J -->|No or timeout| I
  J -->|Yes| K[ModelRouter]
  K --> L[Mock or optional authorized LLM provider]
  L --> M[Customer support draft]
```

M1 is **not** autonomous: Python chooses the next lookup. Future M6 adds a separate read-only autonomous shipment agent and compares it to this baseline.

## Separation of responsibilities

- **Python workflow:** tool choice, early return, error handling and evidence validity.
- **Tool layer:** read-only synthetic records; real customer authorization is not implemented.
- **LLM layer:** grounded draft generation only; model routing based on task type.
- **Pydantic:** coherent output contracts.
- **Tests:** deterministic control flow and provider-failure behavior.

## Safety and external models

Hosted inference is optional. The default `mock` mode requires no token or account. Only use external providers where the account/deployment and service terms permit. Token material is never included in source code. Unknown facts trigger review rather than being invented by an LLM.
