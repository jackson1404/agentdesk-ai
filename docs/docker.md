# Docker Compose — AgentDesk AI

The repository contains **two independently built services**, not a container per AI agent.

- `backend`: Python/FastAPI, synthetic business tools, validated workflow, optional LLM providers.
- `frontend`: React/Vite JavaScript. In dev it runs Vite; in production-style mode, Nginx serves the build and proxies `/api`.

All commands below run from the **repository root**. Docker Desktop (or Docker Engine + Compose plugin) is required.

## Development: automatic reload

```powershell
docker compose -f compose.dev.yaml up --build -d
docker compose -f compose.dev.yaml ps
docker compose -f compose.dev.yaml logs -f
```

Visit:
- React UI: http://localhost:5173
- FastAPI Swagger: http://localhost:8000/docs
- Health: http://localhost:8000/api/health

Both source folders are bind-mounted. Python changes reload through Uvicorn and React changes reload through Vite. Named volumes isolate the frontend's container `node_modules` and persist synthetic ticket records in `ticket_data`. The frontend Vite proxy targets `http://backend:8000` on the Docker network; JavaScript in the browser requests **relative** URLs like `/api/orders`.

Run tests inside containers:

```powershell
docker compose -f compose.dev.yaml exec backend python -m pytest -q
docker compose -f compose.dev.yaml exec frontend npm test
```

Stop development:

```powershell
docker compose -f compose.dev.yaml down
```

## Production-style local run

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f
```

Visit http://localhost:8080 (adjust `APP_PORT` in `.env` if necessary). Only the Nginx frontend port is published to the host; FastAPI port 8000 stays internal. Nginx serves static Vite assets and forwards the original `/api/*` path to `http://backend:8000`. `backend` has a healthcheck; frontend startup waits for the backend to become healthy.

Stop:

```powershell
docker compose down
```

**Use one Compose file at a time.** Both modes intentionally use the same Compose project name, `agentdesk-ai`. Stop a mode before starting the other.

## Model configuration: mock by default

To supply settings locally, copy the template once:

```powershell
Copy-Item .env.example .env
```

The Compose files load the backend's environment from the private root `.env` file when present. With no file, the default `LLM_MODE=mock` works without credentials.

- `LLM_MODE=mock`: deterministic template, free, reproducible.
- `LLM_MODE=azure`: **all active LLM draft tasks** go to the configured authorized Azure OpenAI deployment.
- `LLM_MODE=cloudflare`: provider calls are routed to the configured Cloudflare Workers AI model, only when account eligibility is confirmed.
- `LLM_MODE=hybrid`: lightweight draft and future classification/extraction workers use Cloudflare, while future complex orchestration/evaluation uses Azure.

Ticket SQLite persistence: both Docker Compose modes mount the `ticket_data` named volume at `/app/runtime`, with `TICKET_DB_PATH=/app/runtime/tickets.sqlite3`. The production container still uses a read-only root filesystem and a writable volume for SQLite. Never run `docker compose down -v` unless you intend to delete stored synthetic tickets. The database is not committed to Git and does not contain real customer records.

For the Azure v1 adapter, configure `OPENAI_BASE_URL`, `OPENAI_MODEL_NAME`, and `OPENAI_API_KEY` in the private root `.env`. See [Azure OpenAI v1 Docker setup](azure-v1.md). Recreate the backend container after changing environment variables.

In Milestones 1–2, `intent_classification` and shipment `response_draft` are active. Ticket requests additionally call `information_extraction` and `focused_worker` when configured for live providers. All four are Cloudflare tasks in hybrid mode. Azure orchestration and evaluation remain future tasks. The Azure v1 endpoint has been successfully called from a standalone Docker test; the integrated application flow still needs an end-to-end live check after this change.

**Security:** Credentials must never go in `frontend/` source, `VITE_*` variables, Compose YAML, screenshots or commits. The previous exposed API token must remain revoked. `.env` is gitignored but Docker Compose environment values can still be inspected by someone with Docker daemon access. For a real hosted deployment, use a managed secret store, authenticated API, rate limits, budget controls, HTTPS and proper observability. No real customers are connected here.

## Troubleshooting

- `docker compose config --quiet`: validate YAML, paths and interpolation.
- `docker compose logs backend`: investigate backend startup or model provider failures.
- `docker compose logs frontend`: inspect Vite or Nginx errors.
- Backend `unhealthy`: inspect `/api/health` from inside the container.
- Dev UI cannot load orders: ensure both services are up; Vite must proxy to `backend:8000`, **not localhost:8000 from inside the frontend container**.
- Port in use: stop any separately running Uvicorn/Vite instance or change host port bindings.
- Updates: `git pull --ff-only origin master`, then `docker compose ... up --build -d`.

This is a local containerized integration environment and **not a fully hardened public production service**.
