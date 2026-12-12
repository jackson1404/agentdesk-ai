# Product roadmap (not completed work)

| Milestone | User-facing feature | Pattern demonstrated | Done when |
|---|---|---|---|
| M1 | React shipment enquiry over FastAPI | Deterministic conditional routing + optional LLM draft | API tests, frontend build, lookup and timeout tests pass |
| M2 | Customer intent + support ticket | Routing + Prompt Chaining | Unknown intent clarifies; invalid fields block drafting |
| M3 | Return eligibility | Parallelization (sectioning) | Structured aggregation, selective retry, timeout requires review |
| M4 | Multi-order incident investigation | Orchestrator–Workers | Bounded dynamic plan, concurrent workers, partial failures exposed |
| M5 | Response assurance | Evaluator–Optimizer | Developer-owned rubric, one rewrite, review after repeated failure |
| M6 | Complex shipment agent | Autonomous Agent | Read-only tools, max steps, no invented status, HITL |
| M7 | Portfolio hardening | Evaluation and production engineering | Real-model evaluation, observability, latency and cost tracking, safe demo |

The React + FastAPI architecture is the target stack. The app remains a synthetic-data portfolio prototype. Do not claim future workflows are implemented until the corresponding code and tests exist.
