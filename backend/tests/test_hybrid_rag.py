"""Deterministic coverage for the hybrid policy retrieval pipeline."""
from unittest.mock import Mock

import httpx
import pytest

from agentdesk.rag.embeddings import EmbeddingError, DIMENSIONS
from agentdesk.rag.fusion import reciprocal_rank_fusion
from agentdesk.rag.hybrid import Settings, retrieve
from agentdesk.rag.ingestion import load_chunks
from agentdesk.rag.lexical import bm25
from agentdesk.rag.reranker import JinaReranker, RerankError
from agentdesk.rag.schemas import PolicyHit
from agentdesk.orchestration.planner import mock_plan
from agentdesk.tools.synthetic import SyntheticOrderTools


@pytest.fixture
def repo():
    repository = Mock()
    chunks = [c for c in load_chunks() if c.category == "return"]
    repository.active_chunks.return_value = chunks
    scores = [.392, .404, .20, .19, .325, .10]
    repository.scored_snapshot.return_value = [PolicyHit(**c.model_dump(), similarity=s) for c, s in zip(chunks, scores)]
    return repository


@pytest.fixture
def embed():
    return Mock(return_value=Mock(embed=Mock(return_value=[[1.0] + [0.0] * (DIMENSIONS - 1)])))


def ranker():
    def rank(query, docs):
        return [(i, .95 if "5. Refund assessment" in doc else .12) for i, doc in enumerate(docs)]
    return Mock(return_value=Mock(rank=Mock(side_effect=rank)))


def test_bm25_and_rrf(repo):
    chunks = repo.active_chunks.return_value
    assert bm25("refunds inspection Finance", chunks)[0][0] == chunks[4].id
    assert bm25("zzzzzz", chunks) == []
    ranks = dict(reciprocal_rank_fusion([["a", "b"], ["b", "c"]], k=60))
    assert ranks["b"] == pytest.approx(1/62 + 1/61)
    assert list(ranks)[0] == "b"


def test_broad_policy_and_exact_id_do_not_call_models(repo, embed):
    rerank = ranker()
    for query, strategy in [("What is your refund policy?", "category"), ("RET-001", "exact")]:
        result = retrieve(query, "return", repo, Settings(), embedder_factory=embed, reranker_factory=rerank)
        assert result.diagnostics.strategy == strategy and len(result.sections) == 6
    embed.assert_not_called()
    rerank.assert_not_called()
    result = retrieve("SHP-001", "return", repo, Settings(), embedder_factory=embed)
    assert not result.sections and result.diagnostics.reason_code == "policy_id_not_found"


def test_hybrid_rescues_relevant_low_cosine_and_reranks(repo, embed):
    query = "What is your refund policy?"
    baseline = retrieve(query, "return", repo, Settings(strategy="vector"), force_search=True, embedder_factory=embed)
    assert not baseline.sections
    rr = ranker()
    result = retrieve(query, "return", repo, Settings(), force_search=True, embedder_factory=embed, reranker_factory=rr)
    assert len(result.sections) == 1 and result.sections[0].title.startswith("5.")
    d = next(c for c in result.diagnostics.candidates if c.selected)
    assert d.vector_score == .325 and d.vector_rank == 3 and d.bm25_rank is not None
    assert d.rrf_rank and d.rerank_rank == 1 and d.rerank_score == .95
    assert "reranking" in result.diagnostics.durations_ms
    assert all(c.rejection == "below_reranker_threshold" for c in result.diagnostics.candidates if not c.selected)
    rr.return_value.rank.assert_called_once()


@pytest.mark.parametrize("failure,reason,timed", [(RerankError("offline"), "reranker_unavailable", False),
                                                    (TimeoutError(), "reranker_timeout", True)])
def test_rerank_failure_does_not_publish_candidates(repo, embed, failure, reason, timed):
    result = retrieve("How are refunds assessed?", "return", repo, Settings(), embedder_factory=embed,
                      reranker_factory=Mock(side_effect=failure))
    assert not result.sections and result.diagnostics.reason_code == reason and result.timed_out == timed
    assert result.diagnostics.candidates and not result.diagnostics.selected_ids


def test_explicit_lexical_degradation_and_ablation(repo):
    embed = Mock(side_effect=EmbeddingError("offline"))
    r = retrieve("How are refunds assessed?", "return", repo, Settings(), embedder_factory=embed)
    assert not r.sections and r.diagnostics.reason_code == "embedding_unavailable"
    r = retrieve("How are refunds assessed?", "return", repo, Settings(lexical_fallback=True),
                 embedder_factory=embed, reranker_factory=ranker())
    assert r.sections and r.diagnostics.strategy == "lexical_degraded" and r.diagnostics.degraded
    r = retrieve("How are refunds assessed?", "return", repo, Settings(lexical_fallback=True, reranker="off"),
                 embedder_factory=embed, reranker_factory=Mock(side_effect=AssertionError))
    assert r.sections and r.diagnostics.reranker_model is None


def test_wrong_category_snapshot_rejected(repo, embed):
    repo.scored_snapshot.return_value += [next(c for c in load_chunks() if c.category == "product")]
    r = retrieve("Refund timing?", "return", repo, Settings(), embedder_factory=embed)
    assert not r.sections and r.diagnostics.reason_code == "database_unavailable"


def test_reranker_adapter_validates_indices_and_request(monkeypatch):
    request = Mock(return_value=httpx.Response(200, json={"results": [
        {"index": 1, "relevance_score": .9}, {"index": 0, "relevance_score": .1}]},
        request=httpx.Request("POST", "https://api.jina.ai/v1/rerank")))
    monkeypatch.setattr(httpx, "post", request)
    assert JinaReranker("test-key").rank("refund", ["a", "b"]) == [(1, .9), (0, .1)]
    assert request.call_args.kwargs["json"]["top_n"] == 2
    assert request.call_args.kwargs["json"]["return_documents"] is False
    request.return_value = httpx.Response(200, json={"results": [
        {"index": 1, "relevance_score": .9}, {"index": 1, "relevance_score": .1}]},
        request=httpx.Request("POST", "https://api.jina.ai/v1/rerank"))
    with pytest.raises(RerankError):
        JinaReranker("test-key").rank("refund", ["a", "b"])


def test_specific_refund_question_has_no_unrequested_shipment():
    plan = mock_plan("How many days after delivery can I request a refund?", SyntheticOrderTools())
    assert [(t.kind, t.category) for t in plan.tasks] == [("policy", "return")]


def test_exact_order_policy_id_is_not_purchase():
    plan = mock_plan("Explain ORD-001", SyntheticOrderTools())
    assert [(t.kind, t.category) for t in plan.tasks] == [("policy", "order")]


def test_mixed_requests_share_retrieval_with_independent_lookup(monkeypatch, repo):
    from agentdesk.chat.schemas import ChatRequest
    from agentdesk.chat.service import answer_chat
    from agentdesk.llm.router import ModelRouter
    monkeypatch.setenv("POLICY_MODE", "rag")
    monkeypatch.setenv("RAG_DATABASE_URL", "fixture")
    monkeypatch.setattr("agentdesk.rag.hybrid.PolicyRepository", Mock(return_value=repo))
    response = answer_chat(ChatRequest(message="Where is my mouse? What is your refund policy?"),
                           SyntheticOrderTools(), ModelRouter("mock"))
    policy = next(t for t in response.task_results if t.kind == "policy")
    assert policy.status == "success" and len(policy.policy_sections) == 6
    assert policy.retrieval_diagnostics.strategy == "category"
    assert any(t.kind == "shipment" and t.status == "success" for t in response.task_results)


def test_benchmark_metrics_and_labeled_corpus():
    from agentdesk.rag.evaluate import metrics, run
    result = metrics([(["b", "a"], ["a"]), ([], ["c"]), (["x"], [])], 2)
    assert result == {"recall": .5, "mrr": .25, "precision": .25,
                      "unsupported_acceptance_rate": 1, "answerable": 2, "unsupported": 1}
    benchmark = run()
    assert benchmark["cases"] == 36
    assert benchmark["metrics"]["bm25"]["answerable"] == 32


def test_specific_policy_worker_and_legacy_shipment_share_pipeline(monkeypatch, repo, embed):
    from agentdesk.rag.schemas import RetrievalDiagnostics, RetrievalResult
    from agentdesk.rag.retriever import configured_retrieval
    from agentdesk.orchestration.schemas import PolicyTask
    from agentdesk.orchestration.workers import policy
    monkeypatch.setenv("POLICY_MODE", "rag")
    result = retrieve("When are refunds assessed?", "return", repo, Settings(), embedder_factory=embed,
                      reranker_factory=ranker())
    monkeypatch.setattr("agentdesk.orchestration.workers.configured_policy", Mock(return_value=result))
    task = policy(PolicyTask(id="p", kind="policy", category="return", evidence="When are refunds assessed?", scope="specific"))
    assert task.status == "success" and task.retrieval_diagnostics.strategy == "hybrid"
    assert task.policy_sections[0].title.startswith("5.")
    chunk = next(c for c in load_chunks() if c.category == "shipment")
    fake = Mock(return_value=RetrievalResult(sections=[chunk], diagnostics=RetrievalDiagnostics(
        category="shipment", strategy="lexical_degraded", degraded=True)))
    monkeypatch.setattr("agentdesk.rag.retriever.configured_policy", fake)
    response = configured_retrieval("Why is my parcel late?")
    assert response.status == "resolved" and response.retrieval_diagnostics.degraded
    fake.assert_called_once_with("Why is my parcel late?", "shipment", force_search=True)
