# Security scope

AgentDesk AI is an educational AI engineering portfolio using **synthetic business data only**. It has no real customer identity verification, account authorization, payment or return execution, or order mutation endpoint. It now has an explicitly confirmed **local synthetic support-ticket creation** path, which is not a production support-service integration.

- No API secrets in Git, React bundles, Vite `VITE_*` variables, screenshots or sample data. Only the backend may call provider APIs. Revoke credentials exposed previously.
- `.env` is ignored and optional; default mock mode needs no credentials. Docker Compose environment values are visible to users who can inspect the Docker daemon; use a dedicated secret manager when deploying for real.
- API endpoints are not authenticated and therefore must not be deployed publicly as a production model proxy. Add auth, per-user authorization, rate limiting, abuse protection and approved model budget caps first.
- Frontend and backend are containerized independently. In the production-style local stack, backend port 8000 is not published; Nginx proxies the same-origin `/api/` path. Host port 8080 binds to localhost by default.
- Shipment data access remains read-only. A separate support-ticket workflow stores a **pending synthetic draft** and can insert a local SQLite ticket only after explicit user confirmation. No LLM can authorize this write. It does not send messages, issue refunds, modify orders, or create real support-system tickets.
- The demo ticket approval token is an unscoped opaque draft identifier without identity verification. Without authentication, authorization and rate limits, **never expose this deployment on the public internet or use real customer data**. Implement user identity, authorization boundaries, CSRF controls where applicable, retention/deletion rules and audit trails before production use.
- Unknown shipment evidence requires review and timeouts do not generate invented facts. `review_required` remains a status flag, not an active human-review queue.
- Ticket drafts/tickets are persisted on a local Docker volume (`ticket_data`), and must remain outside version control. Do not delete the volume unless you intend to remove all synthetic tickets.
- Cloud account eligibility, provider permissions and production data policies must be confirmed before using hosted inference.
- Keep `LLM_MODE=mock` for public demos until stronger controls and credentials are securely configured.

This project has not undergone a full security assessment and is not production hardened.
