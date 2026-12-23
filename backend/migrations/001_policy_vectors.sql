CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS policy_chunks (
    id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL,
    version TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('shipment', 'return', 'order', 'product')),
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    filename TEXT NOT NULL,
    embedding_model TEXT NOT NULL,
    embedding vector(1024) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);
