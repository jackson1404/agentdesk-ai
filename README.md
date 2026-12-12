# AgentDesk AI — Agentic Customer Support & Workflow Automation

A single evolving **Python AI application**, not six disconnected notebooks. Synthetic e-commerce records are used to demonstrate customer-support investigation, reliable tool execution, provider-independent LLM integration, and evaluation-driven engineering.

> **Status: Milestone 1 — prototype.** Deterministic shipment investigation and a mock-backed support draft are implemented. The six agentic patterns are future milestones, not completed features. No production customer systems are connected.

## Quick start

Requires Python 3.11+.

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
python -m agentdesk.demo --order ORD-1001
streamlit run streamlit_app.py
```

Default `LLM_MODE=mock` uses no API keys and generates a **deterministic template, not real model inference**. To test a hosted model, copy `.env.example` to a private `.env` and configure credentials for an account and deployment you are authorized to use.

## Current feature: shipment investigation

- `ORD-1001`: order → carrier → verified distribution-centre delay
- `ORD-1002`: order already explains the delay → **early return**
- `ORD-1003`: order → warehouse → verified inventory delay
- `ORD-1004`: order → carrier → no evidence → human review
- `ORD-1005`: unknown order stage → human review

Python selects the correct read-only lookup and never fabricates a delivery status when data is missing or a tool times out. A provider may turn verified evidence into a **draft**, never an independently verified business decision.

## Six patterns within one business application

| Pattern | Planned business feature | Progress |
| --- | --- | --- |
| Routing | Customer-intent dispatch | Planned |
| Prompt Chaining | Ticket extraction → validation → draft | Planned |
| Parallelization | Concurrent return-policy, evidence and risk checks | Planned |
| Orchestrator–Workers | Multi-order incident investigation | Planned |
| Evaluator–Optimizer | Bounded draft review and revision | Planned |
| Autonomous Agent | Read-only, bounded LLM-guided shipment investigation | Planned |

The deterministic shipment workflow is the baseline for comparing a future autonomous implementation.

## LLM design

- Shared model client and deterministic task routing.
- **Mock** by default, for reproducible tests without inference cost.
- **Cloudflare Workers AI candidate** for lightweight classification, extraction, summarization and focused workers, only where account eligibility and access are authorized.
- **Azure OpenAI** for complex reasoning, planning, evaluation and autonomous agent decisions, using an authorized deployment.
- No automatic paid fallback. Validate outputs and enforce explicit budgets before live use.

## Engineering and portfolio

See [architecture](docs/architecture.md), [roadmap](docs/roadmap.md), and [security](SECURITY.md). Automated tests use only synthetic data and do not require network calls.

**Do not commit API tokens, real customer records, internal company files, or screenshots exposing credentials.** This prototype is not a production customer-support system.
