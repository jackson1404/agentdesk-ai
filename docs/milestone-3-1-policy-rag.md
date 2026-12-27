# Milestone 3.1 — Policy knowledge retrieval

## Scope

Four fictional company policies, written as internal support documents, form a corpus of 24 sections:

- [Shipping and Delivery](../backend/data/policies/shipment-policy.md) — SHP-001
- [Returns and Refunds](../backend/data/policies/return-refund-policy.md) — RET-001
- [Order Management](../backend/data/policies/order-management-policy.md) — ORD-001
- [Product Support and Warranty](../backend/data/policies/product-support-policy.md) — PRD-001

The shipment workflow is the only RAG consumer for this milestone. Order, return and product policies are prepared for later milestones. There is no public upload endpoint, policy-only intent, refund execution or account authentication. All data is synthetic; the seven-day waiting period and other conditions are fictional company rules.

## Preparation and query paths

```mermaid
flowchart TD
    A["Approved Markdown policies"] --> B["Validate and split by heading"]
    B --> C["Jina retrieval.passage"]
    C --> D[("pgvector policy_chunks")]
    E["Validated shipment request"] --> F["Parallel coordinator"]
    F --> G["Shipment record worker"]
    F --> H["Jina retrieval.query"]
    H --> D
    D --> I["Top three active shipment passages"]
    I --> J["Python evidence gate"]
    G --> J
    J --> K["Existing response drafting"]
```

The embedding adapter uses `jina-embeddings-v3`, 1024 dimensions and separate query/passage task types. Both ingestion and querying use the same model. The database stores section contents, heading, filename, policy ID, version, category, model, vector and active status. Stable content-derived IDs and a transaction prevent duplicates and preserve the prior active corpus if ingestion fails. Changed/removed sections become inactive on a successful complete-corpus ingestion. The database is a dedicated demo policy store; do not point ingestion at a shared application database.

> Runtime retrieval has been upgraded in [M4.1](milestone-4-1-hybrid-rag.md). The following describes the original vector-only baseline.

At runtime only active shipment sections from the configured model are eligible. The worker retrieves up to three candidates using cosine similarity, filters below `RAG_MIN_SIMILARITY` (initial experimental value 0.45), and passes exact approved passages to the existing response writer. The similarity score is not a calibrated probability. Tune the threshold with real retrieval examples; do not assume it guarantees factual correctness. The model is instructed to keep eligibility conditional and cite only verified information. Response quality evaluation is deferred.

## Run locally

1. Copy `.env.example` to a private root `.env` if you do not already have one. Add your authorized Jina API key. Keep `LLM_MODE=mock` to test real retrieval with deterministic drafting, or use your existing authorized `hybrid` configuration for live drafting.

```dotenv
POLICY_MODE=rag
JINA_API_KEY=your-private-key
RAG_MIN_SIMILARITY=0.45
LLM_MODE=mock
```

2. Start the dev services and wait for PostgreSQL to become healthy:

```powershell
docker compose -f compose.dev.yaml up -d --build --wait
```

3. Ingest the four documents:

```powershell
docker compose -f compose.dev.yaml exec backend python -m agentdesk.rag.ingestion
```

Expected: `Indexed 24 approved policy chunks using jina-embeddings-v3.` This sends document chunks to Jina; the free key has a finite trial balance. Repeat ingestion after editing/versioning policies. Ingestion is explicit, never performed for each chat request. PostgreSQL uses the named `policy_data` volume, separate from SQLite `ticket_data`.

4. Inspect the database:

```powershell
docker compose -f compose.dev.yaml exec postgres psql -U agentdesk -d agentdesk
```

```sql
SELECT policy_id, version, category, count(*) FROM policy_chunks
WHERE is_active GROUP BY policy_id, version, category ORDER BY policy_id;
SELECT policy_id, title, vector_dims(embedding) FROM policy_chunks WHERE is_active;
```

Exit with `\q`. The PostgreSQL port is not exposed on the host by default. For non-demo deployment, configure unique credentials via `RAG_POSTGRES_PASSWORD` and matching `RAG_DATABASE_URL`; the bundled credential is only for local container networking. Do not send real customer data to the hosted embedding service.

5. Open http://localhost:5173 and try:

| Input | Expected behavior |
|---|---|
| Why is ORD-1001 delayed and when can I escalate? | Shipment evidence and retrieved policy references |
| Why hasn't ORD-1003 shipped? | Warehouse evidence and shipment policy passages |
| Why is ORD-1004 delayed? | Missing verified shipment reason; review needed |
| Where is my package? | Existing order ID clarification |
| Create a ticket for my broken Sony headphones | Existing ticket workflow; no RAG call |

Open the Run Inspector to view the embedding model, worker duration, retrieved section text, policy ID/version and similarity score. Results appear in the customer message as retrieved references when both workers resolve.

## Failure handling and tests

Missing key, inaccessible database, provider errors and low/empty similarity results lead to review; a timeout leads to timeout_error. There is no automatic JSON fallback from RAG. The explicit `POLICY_MODE=json` is the unchanged offline fixture mode. The parallel coordinator retains its five-second shared request deadline; each database/HTTP client also has explicit timeouts.

Tests cover parsing, malformed embeddings, task routing, weak and wrong-category results, no fallback, and mock chat integration. CI also runs an actual pgvector service to verify idempotent ingestion, cosine search and active-version replacement using deterministic test vectors. Live Jina retrieval quality, browser and local Docker acceptance should be verified using the commands above.
