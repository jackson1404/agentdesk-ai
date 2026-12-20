# Milestone 2 — Support Ticket Prompt Chaining

## Functional architecture

```mermaid
flowchart TD
    A["Customer asks for a support ticket"] --> B["Chat intent routing"]
    B -->|"support_ticket"| C["AI / mock extracts category, order ID and summary"]
    C --> D["Python validates structured fields, literal order ID and order existence"]
    D --> E{"Issue and order verified?"}
    E -->|"no"| F["Ask for missing details"]
    E -->|"yes"| G["AI / mock drafts short ticket subject"]
    G --> H["Store pending draft in SQLite"]
    H --> I["Display subject, category and verbatim customer message"]
    I --> J{"Customer explicitly confirms?"}
    J -->|"cancel"| K["Cancel pending draft"]
    J -->|"confirm"| L["Atomic SQLite ticket creation"]
    L --> M["Return TKT-ID and status=open"]
```

## Sequence diagram

```mermaid
sequenceDiagram
    autonumber
    actor Customer
    participant Chat as React Chat
    participant API as FastAPI
    participant Router as Intent + Python dispatcher
    participant Model as Cloudflare / mock
    participant Tools as Synthetic order data
    participant Store as SQLite ticket_data
    Customer->>Chat: "My order ORD-1001 is delayed. Create a ticket."
    Chat->>API: POST /api/chat
    API->>Router: Validate and classify
    Router->>Model: Extract ticket details
    Model-->>Router: category, order ID, summary
    Router->>Tools: Verify order exists
    Tools-->>Router: ORD-1001 found
    Router->>Model: Draft ticket subject
    Model-->>Router: Subject JSON
    Router->>Store: Save pending draft
    Store-->>Router: Opaque draft ID
    Router-->>Chat: Ticket preview
    Chat-->>Customer: Review and confirm/cancel
    Customer->>Chat: Confirm & create
    Chat->>API: POST /api/chat (ticket_action=confirm, draft ID)
    API->>Store: Confirm draft atomically
    Store-->>API: Ticket ID, status=open
    API-->>Chat: ticket_created + trace
    Chat-->>Customer: Display ticket ID
```

## Example

Customer: "My order ORD-1001 is delayed. Please create a support ticket."

The chat should return a preview with a category like `delivery_delay`, subject, and the **original customer message**. The customer chooses **Confirm & create** or **Cancel draft**. In mock mode, classification, extraction and drafting are deterministic templates, not an LLM.

Confirming returns a synthetic `TKT-...` ID. A duplicate confirmation request returns the same ticket ID; it does not create a second ticket. Pending drafts expire for confirmation after 30 minutes. A cancelled draft can never be confirmed.

The customer can also type a short `yes` or `confirm` while the current chat has a pending draft; the UI sends an explicit confirmation action with that draft ID.

## Technical boundaries

- The only mutating action is synthetic ticket creation after confirmation. Preparation writes a **pending draft**, not a ticket.
- Original customer message is preserved verbatim as ticket notes. An AI-generated subject/category are **proposed** and shown for explicit review.
- A structured JSON schema validates extraction and subject output. A model-invented order ID is rejected unless present in the message or current synthetic order context.
- In `LLM_MODE=hybrid`, Cloudflare receives the classifier, extraction and subject drafting tasks. Azure is **not** silently used as fallback. Live Cloudflare access must be authorized and tested separately.
- A synthetic order ID must exist and issue details must be present before a draft is saved. Unsupported or incomplete requests are clarified without creating a ticket.
- New chat or browser refresh clears UI state, but SQLite drafts/tickets remain on the Docker volume. No listing or retrieval UI, user identity or access control exists.
- **Not production-ready:** the demo has no authentication, authorization, rate limiting, privacy retention policy, notification integration, human review queue or external ticket platform. Do not store real customer personal data.

## Developer checks

```powershell
docker compose -f compose.dev.yaml up --build -d
docker compose -f compose.dev.yaml exec backend python -m pytest -q
docker compose -f compose.dev.yaml exec frontend npm test
```

Use `http://localhost:5173` and inspect each chat request's trace. Example states:

- `ticket_awaiting_confirmation`: pending draft saved; no ticket exists.
- `ticket_created`: confirmed, synthetic ticket persisted.
- `ticket_cancelled`: draft cancelled; no ticket created.
- `needs_clarification`: required order/issue missing, or invalid confirmation.
- `model_unavailable`: provider failed without paid fallback.

The existing shipment route and `POST /api/investigate` remain supported.
