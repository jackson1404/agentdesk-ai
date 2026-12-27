# M4.1 — Hybrid policy retrieval and reranking

This is an upgrade inside the existing policy worker, shared by M3 shipment assistance and M4 orchestration. It does not replace a workflow pattern, change purchase discovery, or create refunds/tickets without confirmation. The mock/JSON path remains explicitly available.

## Architecture

```mermaid
flowchart TD
    A[Customer message] --> B[Classifier and existing workflow routing]
    B --> C[M4 orchestrator and dependency scheduler]
    B --> D[M3 shipment / policy parallel workers]
    C --> E[Order discovery and business workers]
    C --> F[Policy worker]
    D --> F
    F --> G{Policy query strategy}
    G -->|General or policy ID| H[Active approved sections by category or ID]
    G -->|Specific question| I[Embed query with Jina]
    I --> J[Single bounded active pgvector snapshot]
    J --> K[Cosine ranking top 5]
    J --> L[BM25 ranking top 5]
    K --> M[RRF deduplicate and merge]
    L --> M
    M --> N[Jina cross-encoder reranker]
    N --> O[Relevance threshold and final top 3]
    H --> P[Verified policy evidence]
    O --> P
    P --> Q[Existing aggregation and synthesis]
    E --> Q
    Q --> R[Grounded answer and partial-result handling]
```

### Shared ingestion, not two document pipelines

The original four approved Markdown documents still produce 24 versioned section chunks. Each chunk contains its ID, category, title, content, version, filename and Jina passage embedding. Existing PostgreSQL data is reused; no additional index or migration is required. BM25 reads the same title and content, tokenizes text, and computes term frequency / inverse document frequency over the active category snapshot. It never calls an embedding model. At this size the in-memory lexical ranking is adequate; for a large corpus dedicated lexical indexing and ANN retrieval would be appropriate.

### Retrieval strategy

- General overview (e.g. “What is your refund policy?”): retrieve all approved active return-policy sections; no similarity cutoff, no embedding or reranker call. Exact policy-reference lookup similarly uses active records. Direct overview evidence is bounded to 12 sections and 12,000 characters, with an explicit error instead of silent truncation.
- Specific question (e.g. “How many days after delivery can I request a refund?”): a Jina query embedding and one SQL snapshot yield cosine scores and the corresponding texts for a maximum of 128 active category chunks. Vector and BM25 ranking execute concurrently in Python over that same snapshot (the SQL scoring occurs first). Each returns up to five candidates. Category and embedding model filters are applied before ranking.
- Reciprocal Rank Fusion: sum `1/(60+rank)` over the two lists, ignoring missing ranks. This avoids combining incompatible raw BM25 and cosine scales. At most ten distinct candidates survive.
- Rerank: send the query and fused titles/passages to Jina's cross-encoder endpoint once, validate each returned index and score, and keep the highest scoring three passages with score >= 0.30. The cutoff is provisional, not a calibrated probability. The old 0.45 cosine cutoff is **not** applied before hybrid fusion/reranking.
- RAG mode never silently falls back to JSON. A provider timeout or invalid response fails that policy branch closed; other independent order/support tasks can still complete. An explicitly enabled embedding-failure lexical degradation still requires successful reranking by default. Vector-only and reranker-off settings are explicit experimental comparators, not automatic fallbacks.

## Configuration and setup

Set in the private root `.env` (never commit credentials):

```dotenv
POLICY_MODE=rag
RAG_RETRIEVAL_STRATEGY=hybrid
RAG_RERANK_MODE=jina
JINA_RERANK_MODEL=jina-reranker-v2-base-multilingual
RAG_RERANK_MIN_SCORE=0.30
RAG_TOP_K=3
RAG_MIN_SIMILARITY=0.45
RAG_ALLOW_LEXICAL_FALLBACK=false
```

The existing authorized JINA_API_KEY is used for embeddings and reranking. Hosted calls can consume quota or incur cost. Existing active ingested corpus requires no re-ingestion. If missing, use the M3.1 ingestion command. Restart backend to pick up changed env. New M3 worker deadline is 12 seconds (previously 5) to accommodate the additional hosted call. Each HTTP request has a 3-second timeout; database connect/statement timeouts remain bounded. Overall coordinator may return before a late read-only thread completes.

## Evaluation

Run from repository root:

```sh
docker compose -f compose.dev.yaml exec backend python -m agentdesk.rag.evaluate
docker compose -f compose.dev.yaml exec backend python -m agentdesk.rag.evaluate --live --limit 5
```

The first is offline and uses the checked-in corpus (36 labeled examples, 32 answerable and 4 intentionally unsupported). The second explicitly opts into hosted calls, checks active corpus IDs, and compares thresholded vector baseline, BM25, RRF and final reranked results at the configured k using one query embedding and one reranker call per case. Omit --limit for full evaluation. Metrics are macro recall@k, MRR@k, precision@k (denominator k), unsupported acceptance rate. A candidate-stage acceptance is not a final answer. Provider failures abort rather than silently improving scores. Broad/exact direct routing is deliberately bypassed in this retrieval benchmark to compare like-for-like.

Offline BM25 result on the checked-in labels: recall@3 0.9688, MRR@3 0.9062, precision@3 0.3229, unsupported acceptance 0.50. This small, manually labeled single-corpus benchmark is not an independent test set. The high unsupported acceptance rate illustrates why keyword matching alone is insufficient. Live vector / hybrid / reranker quality, cutoff calibration, actual latency and provider quotas remain unverified.

## Manual scenarios

| Message | Expected workflow |
|---|---|
| Where is my mouse? What is your refund policy? | Independent order lookup/status and general return policy (direct active chunks, no provider query). |
| How many days after delivery can I request a refund? | Specific return question -> BM25, vector, RRF, reranking -> accepted citations or no evidence. |
| Where are my mouse and monitor? What is your refund policy? | Separate targets, clarification where ambiguous, independent direct policy evidence. |
| My mouse is broken; please help and explain your warranty policy. | Purchase discovery / support draft with confirmation gate; independent product policy. |
| Why is ORD-1001 delayed? | M3 shipment worker and shared hybrid shipment policy retrieval. |

Run Inspector exposes strategy, corpus count, vector and BM25 ranks/scores, RRF rank/score, reranking score/rank, chosen and rejected candidates, model identifiers, timing and failure reason. Unselected passage text is not exposed to the drafting model. No customer data or credentials are added to the corpus. This remains the synthetic demo, not a production customer authorization or support system.
