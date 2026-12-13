# Azure OpenAI v1 integration

## Verified configuration contract

Your successful manual Docker test established that the Azure v1 endpoint works with the standard OpenAI SDK. The application adapter now reads these **same three variables**:

```dotenv
LLM_MODE=azure
OPENAI_BASE_URL=https://YOUR-VERIFIED-AZURE-RESOURCE/openai/v1
OPENAI_MODEL_NAME=YOUR-AZURE-DEPLOYMENT-NAME
OPENAI_API_KEY=YOUR-PRIVATE-KEY
```

Copy `.env.example` to a private root `.env` file before editing. The URL must be the **exact authorized endpoint** supplied by Azure, including `/openai/v1`. The model value must be the deployment name that succeeds with your account. A trailing slash is optional; the adapter normalizes it. Do not commit keys.

## Run in Docker development mode

```powershell
docker compose -f compose.dev.yaml up --build -d
docker compose -f compose.dev.yaml exec backend python -c "import os; print({k: bool(os.getenv(k)) for k in ('OPENAI_BASE_URL','OPENAI_MODEL_NAME','OPENAI_API_KEY')})"
```

This verification prints booleans only, not secret values. Compose `env_file` passes the private root `.env` into the backend container. If you edit `.env` while the container is running, recreate it with:

```powershell
docker compose -f compose.dev.yaml up -d --force-recreate
```

To test the **integrated application** (not just the standalone connection script), send a synthetic order inquiry:

```powershell
$body = @{ order_id = "ORD-1001"; question = "Why is my order delayed?" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/investigate" -ContentType "application/json" -Body $body
```

Or select `ORD-1001` in the React UI at http://localhost:5173. The API should return `model_route: "azure"` and `is_ai_draft: true` when the verified evidence is used to generate an LLM draft. If the inference provider fails, the support service returns a grounded deterministic response with `status: "model_unavailable"`, rather than inventing new shipment facts.

To inspect errors without printing credentials:

```powershell
docker compose -f compose.dev.yaml logs --tail 60 backend
```

## Important scope and costs

- **`LLM_MODE=mock`** (the default) never makes inference calls, even when Azure credentials exist.
- **`LLM_MODE=azure`** makes paid Azure requests for the current `response_draft` task. No automatic paid fallback is implemented.
- **`LLM_MODE=hybrid`** currently routes the active `response_draft` task to Cloudflare; it is *not* equivalent to `azure`. Only use that provider when its service eligibility is confirmed.
- The current shipment routing itself is deterministic Python. Unified chat intent routing is the next product milestone.
- Unit tests patch the OpenAI SDK so CI cannot consume paid inference tokens.
- Model-generated answers are drafts and need evaluation, rate limits, and cost guardrails before a public deployment.
