# Security scope

AgentDesk AI is an educational AI engineering portfolio using **synthetic business data only**. It has no real customer identity verification, account authorization, payment or return execution, or order mutation endpoint.

- No API secrets in Git, React bundles, Vite `VITE_*` variables, screenshots or sample data. Only the backend may call provider APIs. Revoke credentials exposed previously.
- `.env` is ignored and optional; default mock mode needs no credentials. Docker Compose environment values are visible to users who can inspect the Docker daemon; use a dedicated secret manager when deploying for real.
- API endpoints are not authenticated and therefore must not be deployed publicly as a production model proxy. Add auth, per-user authorization, rate limiting, abuse protection and approved model budget caps first.
- Frontend and backend are containerized independently. In the production-style local stack, backend port 8000 is not published; Nginx proxies the same-origin `/api/` path. Host port 8080 binds to localhost by default.
- Data access is read-only, no LLM can perform financial/business side effects, unknown evidence requires review, and timeout returns review rather than fabricated facts.
- Cloud account eligibility, provider permissions and production data policies must be confirmed before using hosted inference.
- Keep `LLM_MODE=mock` for public demos until stronger controls and credentials are securely configured.

This project has not undergone a full security assessment and is not production hardened.
