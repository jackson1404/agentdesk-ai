"""RAG contract, ingestion, retrieval and workflow tests without paid inference."""
import os
import shutil
from unittest.mock import Mock

import httpx
import pytest

from agentdesk.chat.schemas import ChatRequest
from agentdesk.chat.service import answer_chat
from agentdesk.llm.router import ModelRouter
from agentdesk.rag.embeddings import DIMENSIONS, EmbeddingError, JinaEmbedder
from agentdesk.rag.ingestion import POLICY_DIR, ingest, load_chunks
from agentdesk.rag.repository import PolicyRepository
from agentdesk.rag.retriever import retrieve_shipment_policy
from agentdesk.rag.schemas import PolicyHit
from agentdesk.tools.synthetic import SyntheticOrderTools


def vector(axis=0):
    result = [0.0] * DIMENSIONS
    result[axis] = 1.0
    return result


def hit(score=0.9, category="shipment"):
    chunk = next(c for c in load_chunks() if c.category == category)
    return PolicyHit(**chunk.model_dump(), similarity=score)


def test_four_approved_documents_produce_stable_sections():
    chunks = load_chunks()
    assert len(chunks) == 24
    assert {chunk.category for chunk in chunks} == {"shipment", "return", "order", "product"}
    assert len({chunk.id for chunk in chunks}) == 24
    assert chunks == load_chunks()
    assert all(chunk.version == "1.0" for chunk in chunks)


def test_ingestion_batches_documents_and_does_not_write_partial_results():
    repository = Mock()
    embedder = Mock()
    embedder.embed.return_value = [vector()] * 24
    assert ingest(repository, embedder) == 24
    texts, task = embedder.embed.call_args.args
    assert task == "retrieval.passage" and len(texts) == 24
    repository.replace_corpus.assert_called_once()
    repository.reset_mock()
    embedder.embed.return_value = [vector()]
    with pytest.raises(ValueError):
        ingest(repository, embedder)
    repository.replace_corpus.assert_not_called()


def test_unapproved_document_rejected(tmp_path):
    shutil.copytree(POLICY_DIR, tmp_path / "policies")
    path = tmp_path / "policies" / "shipment-policy.md"
    path.write_text(path.read_text().replace("approved for synthetic demo", "draft"))
    with pytest.raises(ValueError, match="unapproved"):
        load_chunks(tmp_path / "policies")


def test_jina_request_tasks_and_response_order(monkeypatch):
    request = Mock(return_value=httpx.Response(
        200, json={"data": [{"index": 1, "embedding": vector(1)},
                            {"index": 0, "embedding": vector()}]},
        request=httpx.Request("POST", "https://api.jina.ai/v1/embeddings"),
    ))
    monkeypatch.setattr(httpx, "post", request)
    assert JinaEmbedder("test-key").embed(["a", "b"], "retrieval.passage") == [vector(), vector(1)]
    assert request.call_args.kwargs["json"]["dimensions"] == 1024
    assert request.call_args.kwargs["json"]["task"] == "retrieval.passage"


@pytest.mark.parametrize("invalid", [[0.0] * DIMENSIONS, [1.0], [float("nan")] * DIMENSIONS])
def test_invalid_embeddings_rejected(monkeypatch, invalid):
    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: httpx.Response(
        200, json={"data": [{"index": 0, "embedding": invalid}]},
        request=httpx.Request("POST", "https://api.jina.ai/v1/embeddings"),
    ))
    with pytest.raises(EmbeddingError):
        JinaEmbedder("test-key").embed(["query"], "retrieval.query")


def test_retrieval_uses_query_adapter_and_filters_weak_or_wrong_category():
    embedder = Mock()
    embedder.embed.return_value = [vector()]
    repository = Mock()
    repository.search.return_value = [hit(), hit(0.1), hit(0.95, "return")]
    result = retrieve_shipment_policy("Why is ORD-1001 late?", embedder, repository, 0.45)
    assert result.status == "resolved"
    assert len(result.retrieved_chunks) == 1
    assert result.guidance == [result.retrieved_chunks[0].content]
    embedder.embed.assert_called_once_with(["Why is order late?"], "retrieval.query")
    repository.search.assert_called_once_with(vector(), "shipment", limit=3)


def test_weak_policy_evidence_requires_review():
    embedder = Mock()
    embedder.embed.return_value = [vector()]
    repository = Mock()
    repository.search.return_value = [hit(0.2)]
    result = retrieve_shipment_policy("Unrelated question", embedder, repository, 0.45)
    assert result.status == "needs_review" and not result.guidance
    assert not result.retrieved_chunks


def test_rag_chat_trace_and_no_json_fallback(monkeypatch):
    monkeypatch.setenv("POLICY_MODE", "rag")
    embedder, repository = Mock(), Mock()
    embedder.embed.return_value = [vector()]
    repository.search.return_value = [hit()]
    monkeypatch.setattr("agentdesk.services.parallel.configured_retrieval",
                        lambda question: retrieve_shipment_policy(question, embedder, repository, 0.45))
    tools = SyntheticOrderTools()
    tools.get_support_policy = Mock(side_effect=AssertionError("JSON must not be called"))
    request = ChatRequest(message="Why is ORD-1001 delayed?")
    result = answer_chat(request, tools, ModelRouter("mock"))
    assert result.status == "draft_ready"
    assert result.policy_evidence.source == "pgvector"
    assert any(event.stage == "policy_retrieval" for event in result.trace)
    repository.search.return_value = []
    result = answer_chat(request, tools, ModelRouter("mock"))
    assert result.status == "needs_review"
    assert result.draft_provider is None
    tools.get_support_policy.assert_not_called()


def test_missing_jina_key_fails_closed(monkeypatch):
    monkeypatch.setenv("POLICY_MODE", "rag")
    monkeypatch.delenv("JINA_API_KEY", raising=False)
    result = answer_chat(ChatRequest(message="Why is ORD-1001 delayed?"),
                         SyntheticOrderTools(), ModelRouter("mock"))
    assert result.review_required
    assert result.policy_evidence.retrieval_mode == "rag"
    assert result.draft_provider is None


def test_embedding_timeout_is_reported_without_drafting(monkeypatch):
    monkeypatch.setenv("POLICY_MODE", "rag")
    monkeypatch.setenv("JINA_API_KEY", "test-key")
    monkeypatch.setenv("RAG_DATABASE_URL", "postgresql://test@localhost/test")
    monkeypatch.setattr(httpx, "post", Mock(side_effect=httpx.ReadTimeout("test")))
    result = answer_chat(ChatRequest(message="Why is ORD-1001 delayed?"),
                         SyntheticOrderTools(), ModelRouter("mock"))
    assert result.status == "timeout_error"
    assert result.review_required and result.draft_provider is None
    assert result.policy_evidence.reason_code == "policy_rag_timeout"


@pytest.mark.skipif(not os.getenv("RAG_TEST_DATABASE_URL"), reason="Requires dedicated pgvector test database")
def test_pgvector_ingestion_similarity_and_version_replacement():
    repo = PolicyRepository(os.environ["RAG_TEST_DATABASE_URL"])
    chunks = load_chunks()
    vectors = [vector(0 if c.category == "shipment" else 1) for c in chunks]
    repo.replace_corpus(chunks, vectors)
    repo.replace_corpus(chunks, vectors)
    hits = repo.search(vector(), "shipment", limit=5)
    assert len(hits) == 5
    assert all(h.category == "shipment" and h.similarity == pytest.approx(1) for h in hits)
    revised = [c.model_copy(update={"id": c.id + "-v2", "version": "2.0"}) for c in chunks]
    repo.replace_corpus(revised, vectors)
    assert all(h.version == "2.0" for h in repo.search(vector(), "shipment"))
    active = repo.active_chunks("shipment")
    scored = repo.scored_snapshot(vector(), "shipment")
    assert len(active) == len(scored) == 6
    assert {c.id for c in active} == {c.id for c in scored}
    assert all(c.version == "2.0" and c.similarity == pytest.approx(1) for c in scored)
