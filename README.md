# AgentDesk AI — Agentic Customer Support & Workflow Automation

**Full-stack AI engineering portfolio prototype:** React + Vite **JavaScript** frontend, Python + FastAPI backend, Docker Compose and synthetic business records.

> **Implementation status: Milestone 1.** Deterministic shipment investigation, structured evidence, provider-independent LLM drafting, REST API, React UI and automated tests. **All six agentic patterns are planned; they are not yet implemented.** No actual customer or order systems are connected.

## Quick start with Docker (recommended)

Requires Docker Desktop with the Compose plugin. From the repository root:

**Development (hot reload)**

```powershell
docker compose -f compose.dev.yaml up --build -d
```

Open **http://localhost:5173** (React) or **http://localhost:8000/docs** (FastAPI Swagger).

**Production-style local stack (Nginx + API)**

Stop the development stack first:

```powershell
docker compose -f compose.dev.yaml down
docker compose up --build -d
```

Open **http://localhost:8080**. In this mode, only the frontend port is published; Nginx forwards `/api/` requests to the private backend container.

Read the full [Docker setup and troubleshooting guide](docs/docker.md).

## Run without Docker

Open two terminals:

**Python API**

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
python -m uvicorn agentdesk.api:app --reload --port 8000
```

**React app** (from repository root)

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

## Project structure

```text
agentdesk-ai/
├── backend/
│   ├── agentdesk/          # Reusable Python package: API, workflows, tools, LLM clients
│   ├── data/               # Synthetic order, carrier and warehouse JSON
│   ├── tests/              # Pytest
│   ├── Dockerfile          # development + production stages
│   ├── requirements.txt
│   └── pyproject.toml
├── frontend/
│   ├── src/                # React .jsx and plain JavaScript
│   ├── Dockerfile          # Vite dev + build + Nginx stages
│   ├── nginx.conf          # Production-style /api reverse proxy
│   └── vite.config.js      # Local Docker dev /api proxy
├── compose.yaml            # Production-style local stack
├── compose.dev.yaml        # Development stack with live reload
├── docs/
└── .github/workflows/      # Python, React and Docker CI
```

`backend` is the deployable Python service; **`agentdesk` remains its importable Python package**. `frontend` is standard and correctly spelled (not `frontned`). The two directories represent service boundaries; future AI agents can remain regular Python modules in `backend/agentdesk/` until independent deployment is justified.

## Actual M1 workflow

Browser → React → `POST /api/investigate` → FastAPI → support service → deterministic shipment investigation → synthetic order/carrier/warehouse lookup → verified evidence gate → optional provider-routed LLM draft → JSON response → React trace.

| Synthetic order | Expected outcome |
| --- | --- |
| `ORD-1001` | Order → carrier → verified distribution-centre delay |
| `ORD-1002` | Reason known from order → early return |
| `ORD-1003` | Order → warehouse → verified inventory delay |
| `ORD-1004` | No verified reason → human review |
| `ORD-1005` | Unsupported stage → human review |

On insufficient evidence or timeout, the backend **does not ask an LLM to invent an answer**. See [architecture](docs/architecture.md).

## Real AI inference (optional, not yet acceptance-tested)

Default: `LLM_MODE=mock`, **not a real LLM**. To enable an eligible, authorized provider locally, create a private root `.env` from `.env.example`, configure the provider's server-side credentials and choose the mode.

- `azure`: sends the currently implemented response drafting task to an authorized Azure OpenAI deployment (paid usage may occur).
- `cloudflare`: routes to configured Workers AI only if account eligibility and permission are confirmed.
- `hybrid`: uses task-based routing; currently only `response_draft` is exercised, mapped to Cloudflare. Future agent planning/evaluation routes map to Azure.
- `mock`: deterministic response, no cost or keys; used in automated tests.

The Azure OpenAI v1 provider reads `OPENAI_BASE_URL`, `OPENAI_MODEL_NAME`, and `OPENAI_API_KEY` from the private root `.env`. The adapter uses the Responses API. See [Azure OpenAI v1 setup](docs/azure-v1.md) for the validated configuration and Docker commands.

**Never put tokens in React source, Vite `VITE_*` variables or GitHub.** Live providers, generation reliability and quota handling require separate integration tests and operational controls.

## Planned AI engineering milestones

| Pattern | Feature | Status |
| --- | --- | --- |
| Routing | Customer-intent dispatch | Planned |
| Prompt Chaining | Extract → validate → draft ticket | Planned |
| Parallelization | Concurrent return checks | Planned |
| Orchestrator–Workers | Multi-order incident analysis | Planned |
| Evaluator–Optimizer | Bounded response review | Planned |
| Autonomous Agent | Read-only bounded shipment tool use | Planned |

See [roadmap](docs/roadmap.md) and [security](SECURITY.md). This is a portfolio prototype, **not a production customer support deployment**.
