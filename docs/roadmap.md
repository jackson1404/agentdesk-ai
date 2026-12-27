# AgentDesk AI — product roadmap

The existing shipment investigation and Docker services are the completed **technical foundation**. The customer-facing product begins with a **unified chat**, not one page per agent pattern.

| Milestone | User-facing experience | Engineering pattern | Status |
|---|---|---|---|
| Foundation | Shipment investigation with synthetic tools, React/FastAPI and Docker | Deterministic workflow | Implemented |
| M1 | Unified Chat + Run Inspector; classify intents and route shipment cases | Routing, validated JSON and task-based LLM selection | Implemented in this milestone |
| M2 | Extract, validate, draft and explicitly confirm synthetic support tickets | Prompt Chaining + confirmation gate + SQLite | Implemented in this milestone |
| M2.1 | Discover purchases and select order items; general support | Entity resolution + minimal selection state | Implemented |
| M2.2 | Interpret flexible complaint and purchase references | Semantic extraction + validated structured business search | Implemented |
| M3 | Explain a shipment and safe next steps | Parallel shipment evidence + policy workers and deterministic aggregation | Implemented |
| M3.1 | Retrieve approved shipment guidance from policy documents | Jina embeddings + pgvector + grounded drafting | Implemented (opt-in RAG) |
| M4 | Multi-order incidents, missing IDs, mixed intents and policy questions | Orchestrator–Workers, dependency scheduling, resumable selection and aggregation | Implemented (synthetic demo) |
| M4.1 | Reliable broad and specific policy responses; inspect retrieval ranks | Direct category/ID lookup, hybrid BM25 + pgvector, RRF, cross-encoder reranking, benchmark | Implemented (live evaluation pending) |
| M5 | Evaluate and revise drafts | Evaluator–Optimizer with bounded iterations | Planned |
| M6 | Investigate complex shipments dynamically | Bounded autonomous tool selection + HITL | Planned |
| M7 | Production engineering and portfolio evaluation | Persistent history, robust evaluations, observability, budgets | Planned |

**Current limits:** Mock mode is deterministic rules, **not AI inference**. In hybrid mode, real Cloudflare inference is used for classification and drafting when the account is eligible and credentials are configured. Azure orchestration and synthesis are invoked for the M4 route in hybrid mode; hosted inference acceptance remains pending. The UI's conversation exists only in React memory; M4 continuation state is bounded in-process and expires after 30 minutes; no human-review queue or persisted chat history exists. M2 adds persisted synthetic ticket drafts and records behind explicit customer confirmation. M3 uses read-only synthetic workers and a thread-based coordinator because the current tool contracts are synchronous. Verify real-provider performance separately.
