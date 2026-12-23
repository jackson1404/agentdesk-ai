"""Transactional ingestion and bounded exact cosine retrieval using pgvector."""
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from agentdesk.rag.embeddings import MODEL, validate_vector
from agentdesk.rag.schemas import Category, PolicyChunk, PolicyHit

MIGRATION = Path(__file__).resolve().parents[2] / "migrations" / "001_policy_vectors.sql"


def vector_parameter(vector: list[float]) -> str:
    return "[" + ",".join(str(value) for value in validate_vector(vector)) + "]"


class PolicyRepository:
    def __init__(self, dsn: str | None = None):
        self.dsn = dsn if dsn is not None else os.getenv("RAG_DATABASE_URL", "")
        if not self.dsn:
            raise ValueError("RAG database URL is not configured")

    def _connect(self):
        return psycopg.connect(self.dsn, connect_timeout=2,
                               options="-c statement_timeout=2500 -c lock_timeout=2000")

    def replace_corpus(self, chunks: list[PolicyChunk], vectors: list[list[float]]) -> None:
        if not chunks or len(chunks) != len(vectors) or len({c.id for c in chunks}) != len(chunks):
            raise ValueError("Incomplete or duplicate policy corpus")
        rows = [(c.id, c.policy_id, c.version, c.category, c.title, c.content,
                 c.filename, MODEL, vector_parameter(v)) for c, v in zip(chunks, vectors)]
        with self._connect() as connection, connection.cursor() as cursor:
            cursor.execute(MIGRATION.read_text(encoding="utf-8"))
            cursor.execute("LOCK TABLE policy_chunks IN SHARE ROW EXCLUSIVE MODE")
            # Only replace the complete, dedicated demo corpus after embeddings succeed.
            # This transaction preserves the previous active corpus if any write fails.
            cursor.execute("UPDATE policy_chunks SET is_active = FALSE WHERE is_active")
            cursor.executemany("""
                INSERT INTO policy_chunks
                  (id, policy_id, version, category, title, content, filename, embedding_model, embedding)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::vector)
                ON CONFLICT (id) DO UPDATE SET
                  embedding = EXCLUDED.embedding, embedding_model = EXCLUDED.embedding_model,
                  is_active = TRUE
            """, rows)

    def search(self, vector: list[float], category: Category, limit: int = 3) -> list[PolicyHit]:
        if not 1 <= limit <= 5:
            raise ValueError("Policy retrieval limit must be between 1 and 5")
        query = vector_parameter(vector)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("""
                SELECT id, policy_id, version, category, title, content, filename,
                       1 - (embedding <=> %s::vector) AS similarity
                FROM policy_chunks
                WHERE is_active AND category = %s AND embedding_model = %s
                ORDER BY embedding <=> %s::vector, id
                LIMIT %s
            """, (query, category, MODEL, query, limit))
            return [PolicyHit.model_validate(row) for row in cursor.fetchall()]
