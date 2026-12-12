# Product roadmap (not completed work)

| Milestone | User-facing feature | Pattern demonstrated | Done when |
|---|---|---|---|
| M1 | Shipment enquiry | Deterministic conditional routing + optional LLM draft | Early-return, carrier, warehouse, timeout and review tests pass |
| M2 | Intent classification + support ticket | Routing + Prompt Chaining | Invalid fields block drafting; ambiguous intents clarify |
| M3 | Return eligibility | Parallelization (sectioning) | Structured aggregation, per-check retry, timeout triggers review |
| M4 | Multi-order incident investigation | Orchestrator–Workers | Bounded dynamic plan, worker concurrency, partial failures exposed |
| M5 | Response assurance | Evaluator–Optimizer | Developer-owned rubric, one rewrite, review after repeated failure |
| M6 | Complex shipment agent | Autonomous Agent | Safe read-only tool calls, max steps, no fabricated status, HITL |
| M7 | Portfolio hardening | Evaluation / production engineering | Real-model evals, latency/tokens/cost, CI, docs and safe demo |

Do not claim stages are implemented until code and tests exist. Add enterprise authentication, persistent state, and side-effect operations only after explicit requirements, authorization and relevant controls.
