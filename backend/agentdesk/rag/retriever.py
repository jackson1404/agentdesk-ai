"""Retrieve approved shipment policy passages, with no generation or business writes."""
import math
import re


from agentdesk.rag.embeddings import Embedder, EmbeddingError, MODEL
from agentdesk.rag.hybrid import configured_policy
from agentdesk.rag.repository import PolicyRepository
from agentdesk.schemas import PolicyEvidence
from agentdesk.rag.schemas import Category, PolicyHit


def retrieve_policy_sections(
    question: str, embedder: Embedder, repository: PolicyRepository, min_similarity: float, category: Category,
) -> list[PolicyHit]:
    if not math.isfinite(min_similarity) or not 0 < min_similarity <= 1:
        raise ValueError("RAG minimum similarity must be in (0, 1]")
    # Identifiers are not needed for policy search. The shipment worker resolves orders.
    query = re.sub(r"\bORD-[A-Za-z0-9-]+\b", "order", question, flags=re.I).strip()
    vectors = embedder.embed([query], "retrieval.query")
    if len(vectors) != 1:
        raise EmbeddingError("Expected one query embedding")
    candidates = repository.search(vectors[0], category, limit=3)
    return [hit for hit in candidates if hit.category == category and hit.similarity >= min_similarity]


def retrieve_shipment_policy(
    question: str, embedder: Embedder, repository: PolicyRepository, min_similarity: float,
) -> PolicyEvidence:
    hits = retrieve_policy_sections(question, embedder, repository, min_similarity, "shipment")
    if not hits:
        return rag_unavailable("policy_no_relevant_chunks")
    return PolicyEvidence(
        status="resolved", topic="shipment_delay", source="pgvector",
        retrieval_mode="rag", embedding_model=MODEL, retrieved_chunks=hits,
        guidance=[hit.content for hit in hits], review_required=False,
    )


def rag_unavailable(reason_code: str, timed_out: bool = False) -> PolicyEvidence:
    return PolicyEvidence(
        status="timeout_error" if timed_out else "needs_review",
        topic="shipment_delay", retrieval_mode="rag", embedding_model=MODEL,
        reason_code=reason_code, review_required=True,
    )


def configured_retrieval(question: str) -> PolicyEvidence:
    result = configured_policy(question, "shipment", force_search=True)
    diag = result.diagnostics
    if not result.sections:
        code = ("policy_rag_timeout" if result.timed_out else
                "policy_no_relevant_chunks" if diag.reason_code in {"no_relevant_evidence", "corpus_empty"}
                else "policy_rag_unavailable")
        return rag_unavailable(code, result.timed_out).model_copy(update={"retrieval_diagnostics": diag})
    return PolicyEvidence(status="resolved", topic="shipment_delay", source="pgvector",
                          retrieval_mode="rag", embedding_model=diag.embedding_model,
                          retrieved_chunks=result.sections, guidance=[c.content for c in result.sections],
                          review_required=False, retrieval_diagnostics=diag)
