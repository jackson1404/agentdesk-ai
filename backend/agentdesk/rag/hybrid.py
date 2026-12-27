"""Shared retrieval strategy, BM25 + pgvector candidates, RRF and reranking."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import math
import os
import re
from time import perf_counter

import psycopg

from agentdesk.rag.embeddings import EmbeddingError, JinaEmbedder, MODEL
from agentdesk.rag.fusion import reciprocal_rank_fusion
from agentdesk.rag.lexical import bm25
from agentdesk.rag.repository import PolicyRepository
from agentdesk.rag.reranker import DEFAULT_MODEL, JinaReranker, RerankError
from agentdesk.rag.schemas import (
    CandidateDiagnostic, Category, PolicyChunk, PolicyHit, RetrievalDiagnostics, RetrievalResult,
)

POLICY_ID = re.compile(r"\b(?:SHP|RET|ORD|PRD)-\d{3}\b", re.I)
GENERAL = re.compile(
    r"(?:what (?:is|are) |explain |show me |tell me about )?(?:(?:your|the) )?"
    r"(?:returns?(?: and refunds?)?|refunds?|warranty|product support|shipping|shipment(?: delay)?|delivery|order management|cancellation)"
    r"(?: polic(?:y|ies))?[?.!\s]*", re.I)


@dataclass(frozen=True)
class Settings:
    strategy: str = "hybrid"
    reranker: str = "jina"
    reranker_model: str = DEFAULT_MODEL
    vector_min: float = 0.45
    rerank_min: float = 0.30
    top_k: int = 3
    candidate_k: int = 5
    rrf_k: int = 60
    lexical_fallback: bool = False

    def __post_init__(self):
        if self.strategy not in {"hybrid", "vector"} or self.reranker not in {"jina", "off"}:
            raise ValueError("Invalid retrieval or reranker mode")
        if not (math.isfinite(self.vector_min) and 0 < self.vector_min <= 1 and
                math.isfinite(self.rerank_min) and 0 <= self.rerank_min <= 1):
            raise ValueError("Invalid retrieval threshold")
        if not 1 <= self.top_k <= self.candidate_k <= 5 or not 1 <= self.rrf_k <= 100:
            raise ValueError("Invalid retrieval limits")

    @classmethod
    def from_env(cls):
        fallback = os.getenv("RAG_ALLOW_LEXICAL_FALLBACK", "false").lower()
        if fallback not in {"true", "false"}:
            raise ValueError("Invalid fallback configuration")
        return cls(strategy=os.getenv("RAG_RETRIEVAL_STRATEGY", "hybrid"),
                   reranker=os.getenv("RAG_RERANK_MODE", "jina"),
                   reranker_model=os.getenv("JINA_RERANK_MODEL", DEFAULT_MODEL),
                   vector_min=float(os.getenv("RAG_MIN_SIMILARITY", "0.45")),
                   rerank_min=float(os.getenv("RAG_RERANK_MIN_SCORE", "0.30")),
                   top_k=int(os.getenv("RAG_TOP_K", "3")), lexical_fallback=fallback == "true")


def query_strategy(question: str, scope: str = "auto", force_search: bool = False) -> str:
    if not force_search:
        if POLICY_ID.search(question):
            return "exact"
        if scope == "general" or (scope == "auto" and GENERAL.fullmatch(question.strip())):
            return "category"
    return "search"


def retrieve(question: str, category: Category, repository, settings: Settings,
             *, scope: str = "auto", force_search: bool = False,
             embedder_factory=JinaEmbedder, reranker_factory=JinaReranker) -> RetrievalResult:
    """Resolve one policy request. No generated text or unauthorized corpus fallback."""
    strategy = query_strategy(question, scope, force_search)
    diagnostics = RetrievalDiagnostics(category=category, strategy=settings.strategy if strategy == "search" else strategy)
    start = perf_counter()

    def finish(sections=None, reason=None, timeout=False):
        diagnostics.reason_code = reason
        diagnostics.durations_ms["total"] = round((perf_counter() - start) * 1000)
        selected_ids = {c.id for c in sections or []}
        diagnostics.selected_ids = [c.id for c in sections or []]
        for candidate in diagnostics.candidates:
            candidate.selected = candidate.chunk_id in selected_ids
            if not candidate.selected and not candidate.rejection:
                candidate.rejection = reason or "outside_final_top_k"
        return RetrievalResult(sections=sections or [], diagnostics=diagnostics, timed_out=timeout)

    def timed(stage, call):
        t = perf_counter()
        try:
            return call()
        finally:
            diagnostics.durations_ms[stage] = round((perf_counter() - t) * 1000)

    def checked(chunks):
        if len(chunks) > 128 or any(c.category != category for c in chunks) or len({c.id for c in chunks}) != len(chunks):
            raise ValueError("Invalid active category snapshot")
        return chunks

    if strategy in {"category", "exact"}:
        try:
            chunks = checked(timed("database", lambda: repository.active_chunks(category)))
        except (TimeoutError, psycopg.errors.QueryCanceled, psycopg.errors.ConnectionTimeout):
            return finish(reason="database_timeout", timeout=True)
        except (psycopg.Error, ValueError):
            return finish(reason="database_unavailable")
        diagnostics.corpus_count = len(chunks)
        if strategy == "exact":
            ids = {m.upper() for m in POLICY_ID.findall(question)}
            chunks = [c for c in chunks if c.policy_id in ids]
            if {c.policy_id for c in chunks} != ids:
                return finish(reason="policy_id_not_found")
        if not chunks:
            return finish(reason="corpus_empty")
        # Complete broad policy only if it fits budget; never silently truncate a whole-policy request.
        if len(chunks) > 12 or sum(len(c.content) for c in chunks) > 12000:
            return finish(reason="category_context_limit")
        chunks = sorted(chunks, key=lambda c: (c.policy_id, c.title, c.id))
        diagnostics.candidates = [CandidateDiagnostic(chunk_id=c.id, title=c.title, policy_id=c.policy_id) for c in chunks]
        return finish(chunks)

    query = re.sub(r"\bORD-[A-Za-z0-9-]+\b", "order", question, flags=re.I).strip()
    vector = None
    try:
        def embed():
            vectors = embedder_factory().embed([query], "retrieval.query")
            if len(vectors) != 1:
                raise EmbeddingError("Expected one query embedding")
            return vectors[0]
        vector = timed("embedding", embed)
        diagnostics.embedding_model = MODEL
    except (EmbeddingError, TimeoutError) as exc:
        if not settings.lexical_fallback or settings.strategy != "hybrid":
            return finish(reason="embedding_timeout" if isinstance(exc, TimeoutError) else "embedding_unavailable",
                          timeout=isinstance(exc, TimeoutError))
        diagnostics.strategy = "lexical_degraded"
        diagnostics.degraded = True

    try:
        chunks = checked(timed("database", lambda: repository.scored_snapshot(vector, category)
                              if vector is not None else repository.active_chunks(category)))
    except (TimeoutError, psycopg.errors.QueryCanceled, psycopg.errors.ConnectionTimeout):
        return finish(reason="database_timeout", timeout=True)
    except (psycopg.Error, ValueError):
        return finish(reason="database_unavailable")
    diagnostics.corpus_count = len(chunks)
    if not chunks:
        return finish(reason="corpus_empty")
    by_id = {c.id: c for c in chunks}
    details = {c.id: CandidateDiagnostic(chunk_id=c.id, title=c.title, policy_id=c.policy_id) for c in chunks}

    def vector_rank():
        return sorted((c for c in chunks if isinstance(c, PolicyHit)),
                      key=lambda c: (-c.similarity, c.id))[:settings.candidate_k]

    if settings.strategy == "vector":
        ranked = timed("vector_ranking", vector_rank)
        diagnostics.vector_threshold = settings.vector_min
        for rank, c in enumerate(ranked, 1):
            d = details[c.id]
            d.vector_score, d.vector_rank = c.similarity, rank
            if c.similarity < settings.vector_min:
                d.rejection = "below_vector_threshold"
        diagnostics.candidates = [details[c.id] for c in ranked]
        selected = [c for c in ranked if c.similarity >= settings.vector_min][:settings.top_k]
        return finish(selected, None if selected else "no_relevant_evidence")

    # Both ranks are computed from precisely the same active SQL snapshot.
    # The embedding/SQL stage already computed the cosine scores; lexical ranking needs only text.
    rankings_start = perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        vec_future = pool.submit(vector_rank)
        lex_future = pool.submit(bm25, query, chunks, limit=settings.candidate_k)
        vector_hits, lexical_hits = vec_future.result(), lex_future.result()
    diagnostics.durations_ms["parallel_ranking"] = round((perf_counter() - rankings_start) * 1000)
    for rank, c in enumerate(vector_hits, 1):
        details[c.id].vector_score, details[c.id].vector_rank = c.similarity, rank
    for rank, (chunk_id, score) in enumerate(lexical_hits, 1):
        details[chunk_id].bm25_score, details[chunk_id].bm25_rank = score, rank
    fused = timed("fusion", lambda: reciprocal_rank_fusion([
        [c.id for c in vector_hits], [cid for cid, _ in lexical_hits]], k=settings.rrf_k))
    for rank, (chunk_id, score) in enumerate(fused, 1):
        details[chunk_id].rrf_score, details[chunk_id].rrf_rank = score, rank
    diagnostics.candidates = [details[cid] for cid, _ in fused]
    if not fused:
        return finish(reason="no_relevant_evidence")
    ordered = [by_id[cid] for cid, _ in fused]

    if settings.reranker == "jina":
        diagnostics.reranker_model = settings.reranker_model
        diagnostics.rerank_threshold = settings.rerank_min
        try:
            reranked = timed("reranking", lambda: reranker_factory(model=settings.reranker_model).rank(
                query, [c.embedding_text() for c in ordered]))
            if (len(reranked) != len(ordered) or {i for i, _ in reranked} != set(range(len(ordered)))
                    or any(not math.isfinite(s) or not 0 <= s <= 1 for _, s in reranked)):
                raise RerankError("Invalid candidate ranking")
        except (RerankError, TimeoutError) as exc:
            return finish(reason="reranker_timeout" if isinstance(exc, TimeoutError) else "reranker_unavailable",
                          timeout=isinstance(exc, TimeoutError))
        selected = []
        for rank, (index, score) in enumerate(sorted(reranked, key=lambda x: (-x[1], x[0])), 1):
            c = ordered[index]
            details[c.id].rerank_rank, details[c.id].rerank_score = rank, score
            if score >= settings.rerank_min and len(selected) < settings.top_k:
                selected.append(c)
            elif score < settings.rerank_min:
                details[c.id].rejection = "below_reranker_threshold"
    else:
        # Explicit ablation mode, not an implicit failure fallback.
        diagnostics.vector_threshold = settings.vector_min
        selected = []
        for c in ordered:
            d = details[c.id]
            if (d.vector_score is not None and d.vector_score >= settings.vector_min) or d.bm25_score:
                if len(selected) < settings.top_k:
                    selected.append(c)
            else:
                d.rejection = "no_lexical_match_or_vector_threshold"
    return finish(selected, None if selected else "no_relevant_evidence")


def configured_policy(question: str, category: Category, *, scope="auto", force_search=False) -> RetrievalResult:
    try:
        settings = Settings.from_env()
        repo = PolicyRepository()
    except ValueError:
        return RetrievalResult(diagnostics=RetrievalDiagnostics(
            category=category, strategy="hybrid", reason_code="invalid_retrieval_configuration"))
    return retrieve(question, category, repo, settings, scope=scope, force_search=force_search)
