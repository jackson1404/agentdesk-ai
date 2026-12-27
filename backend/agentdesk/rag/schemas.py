"""Shared policy chunk and retrieval contracts."""
from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["shipment", "return", "order", "product"]


class PolicyChunk(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    policy_id: str = Field(pattern=r"^[A-Z]{3}-[0-9]{3}$")
    version: str = Field(pattern=r"^[0-9]+\.[0-9]+$")
    category: Category
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=1200)
    filename: str = Field(min_length=1, max_length=100)

    def embedding_text(self) -> str:
        return f"{self.title}\n{self.content}"


class PolicyHit(PolicyChunk):
    similarity: float = Field(ge=-1, le=1, allow_inf_nan=False)


class CandidateDiagnostic(BaseModel):
    """Rank/score metadata only; unselected passages are not passed to the LLM."""
    chunk_id: str
    title: str
    policy_id: str
    vector_score: float | None = None
    vector_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    rrf_score: float | None = None
    rrf_rank: int | None = None
    rerank_score: float | None = None
    rerank_rank: int | None = None
    selected: bool = False
    rejection: str | None = None


class RetrievalDiagnostics(BaseModel):
    category: Category
    strategy: Literal["category", "exact", "vector", "hybrid", "lexical_degraded"]
    corpus_count: int = 0
    candidates: list[CandidateDiagnostic] = Field(default_factory=list)
    selected_ids: list[str] = Field(default_factory=list)
    reason_code: str | None = None
    embedding_model: str | None = None
    reranker_model: str | None = None
    vector_threshold: float | None = None
    rerank_threshold: float | None = None
    durations_ms: dict[str, int] = Field(default_factory=dict)
    degraded: bool = False


class RetrievalResult(BaseModel):
    sections: list[PolicyChunk | PolicyHit] = Field(default_factory=list)
    diagnostics: RetrievalDiagnostics
    timed_out: bool = False
