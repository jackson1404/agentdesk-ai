# AgentDesk AI — Agentic Customer Support & Workflow Automation

**React + Vite (JavaScript) frontend · FastAPI (Python) backend · Synthetic e-commerce records**

One evolving, real-world-style AI engineering application that will integrate six architecture patterns as business features, rather than six unrelated notebooks.

> **Current status: Milestone 1 — shipment investigation prototype.** A deterministic read-only investigation, mock-backed support draft, API and React UI are implemented in this feature branch. The six agentic patterns are future milestones, not completed features. No real customer systems are connected.

## Local setup (two terminals)

Requires Python 3.11+ and a recent Node.js version compatible with Vite (20.19+ or 22.12+).

### Terminal A — Python API

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
uvicorn agentdesk.api:app --reload --port 8000
```

API: http://127.0.0.1:8000/docs

### Terminal B — React frontend

```bash
cd frontend
npm install
npm test
npm run dev
```

Open http://localhost:5173. The Vite development proxy forwards `/api` to the local FastAPI server.

### Mock mode and hosted providers

The default `LLM_MODE=mock` produces deterministic text, **not real AI inference**, and requires no API keys. Live providers are optional: copy `.env.example` to a private `.env` and configure credentials only for eligible, authorized accounts. Available modes: `mock`, `cloudflare`, `azure`, and `hybrid`. Model routing is task-based; no automatic paid fallback.

**Never place Azure or Cloudflare secrets in Vite environment variables or JavaScript source code.** All provider calls stay on the Python backend.

## Current workflow

1. React submits customer text and synthetic order ID to `POST /api/investigate`.
2. FastAPI validates request shape with Pydantic.
3. Python reads synthetic order details and **returns early** if the order record explains the delay.
4. Otherwise, Python selects carrier or warehouse lookup based on order stage.
5. If evidence is missing or a tool times out, it returns a review-required result **without invoking the LLM**.
6. If verified evidence exists, a shared model router supplies a mock response or requests an optional hosted-model draft.
7. The frontend displays the response, investigation status, trace of tools used, and structured evidence.

### Sample orders

| Order | Outcome |
| --- | --- |
| ORD-1001 | Order → carrier → distribution-centre delay |
| ORD-1002 | Order provides weather delay → early return |
| ORD-1003 | Order → warehouse → inventory delay |
| ORD-1004 | Carrier has no verified reason → human review |
| ORD-1005 | Unsupported stage → human review |

## Backend API

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/api/health` | GET | API and inference-mode health |
| `/api/orders` | GET | Synthetic order choices |
| `/api/investigate` | POST | Investigation and draft generation |

Example request:

```json
{"order_id":"ORD-1001","question":"Where is my shipment?"}
```

## Six planned patterns, integrated into one application

| Pattern | Business feature | Status |
| --- | --- | --- |
| Routing | Customer-intent dispatch | Planned |
| Prompt Chaining | Extract ticket → validate → draft | Planned |
| Parallelization | Independent return-policy, evidence and risk checks | Planned |
| Orchestrator–Workers | Dynamic multi-order incident investigation | Planned |
| Evaluator–Optimizer | Bounded draft review and revision | Planned |
| Autonomous Agent | Safe, read-only, bounded LLM-guided shipment investigation | Planned |

The deterministic shipment baseline will later be compared against the autonomous agent.

## Engineering evidence and security

Tests use mock responses and synthetic data, so CI requires **no secrets**. The frontend runs unit tests and a production build; backend tests cover endpoint validation, correct lookup selection, early termination and unresolved cases.

See [architecture](docs/architecture.md), [roadmap](docs/roadmap.md), and [security](SECURITY.md). This prototype is not approved for production customer-support use; authentication, authorization, rate limiting and audit controls are future work.
