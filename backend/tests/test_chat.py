"""Milestone 1: chat intent, dispatch and error contracts. No external model calls."""
import json
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from agentdesk.api import app
from agentdesk.chat.intent import InvalidClassificationError, mock_classification
from agentdesk.chat.schemas import ChatRequest, IntentClassification
from agentdesk.chat.service import answer_chat
from agentdesk.llm.providers import ProviderError
from agentdesk.llm.router import ModelRouter
from agentdesk.tools.synthetic import SyntheticOrderTools

client = TestClient(app)


@pytest.fixture(autouse=True)
def mock_mode(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")


def send(message, **kwargs):
    return client.post("/api/chat", json={"message": message, **kwargs})


def test_chat_shipment_uses_real_existing_tools_and_mock_draft():
    response = send("Why is my order ORD-1001 delayed?")
    assert response.status_code == 200
    data = response.json()
    assert data["intent"] == "shipment_investigation"
    assert data["status"] == "draft_ready"
    assert data["order_id"] == "ORD-1001"
    assert data["classification_provider"] == "mock"
    assert data["draft_provider"] == "mock"
    assert data["is_ai_draft"] is False
    assert data["evidence"]["delay_reason"] == "Distribution center delay"
    assert data["policy_evidence"]["status"] == "resolved"
    assert data["policy_evidence"]["escalation_after_days"] == 7
    assert [s["stage"] for s in data["trace"]] == [
        "request_validation", "intent_classification", "workflow_dispatch",
        "parallel_dispatch", "shipment_evidence_worker", "order_lookup",
        "carrier_lookup", "support_policy_worker", "parallel_aggregation",
        "response_draft",
    ]
    workers = {s["worker"] for s in data["trace"] if s["worker"]}
    assert workers == {"shipment_evidence", "support_policy"}
    assert data["request_id"]


def test_missing_order_id_discovers_candidates_without_guessing():
    data = send("Where is my package?").json()
    assert data["status"] == "needs_clarification"
    assert data["intent"] == "orchestration"
    assert data["pending_selections"]
    assert any(r["status"] == "blocked" for r in data["task_results"])


def test_context_order_id_enables_a_follow_up():
    data = send("Why is my shipment delayed?", context_order_id="ORD-1003").json()
    assert data["status"] == "draft_ready"
    assert data["order_id"] == "ORD-1003"
    assert data["evidence"]["tool_trace"] == ["order_lookup", "warehouse_lookup"]


def test_two_order_ids_investigated_by_orchestrator():
    data = send("Why are ORD-1001 and ORD-1002 delayed?").json()
    assert data["status"] == "draft_ready"
    assert data["intent"] == "orchestration"
    assert {e["order_id"] for r in data["task_results"] for e in r["shipment_evidence"]} == {"ORD-1001", "ORD-1002"}


@pytest.mark.parametrize("message,intent,expected_status", [
    ("Please create a support ticket for me", "support_ticket", "needs_clarification"),
    ("I need to return my order ORD-1001", "return_request", "not_implemented"),
])
def test_ticket_clarifies_missing_details_and_return_is_unavailable(message, intent, expected_status):
    data = send(message).json()
    assert data["status"] == expected_status
    assert data["intent"] == intent
    assert data["evidence"] is None
    assert data["ticket_preview"] is None
    if intent == "return_request":
        assert "No business action" in data["answer"]
    else:
        assert "order" in data["answer"].lower()


def test_unknown_message_and_general_greeting():
    assert send("Analyze climate volatility").json()["status"] == "needs_clarification"
    assert send("hello").json()["intent"] == "general"


def test_missing_or_whitespace_only_question_rejected():
    assert client.post("/api/chat", json={}).status_code == 422
    assert send("  ").status_code == 422
    assert send("Hello", context_order_id="../oops").status_code == 422


def test_unverified_evidence_skips_llm_draft():
    data = send("Why is my order ORD-1004 delayed?").json()
    assert data["status"] == "needs_review"
    assert data["review_required"] is True
    assert data["draft_provider"] is None
    assert data["policy_evidence"]["status"] == "resolved"
    assert data["trace"][-1]["outcome"] == "skipped"


def test_model_output_must_be_valid_json_and_schema():
    from agentdesk.chat.intent import classify_intent
    fake = ModelRouter("hybrid", {"cloudflare": Mock(generate=Mock(return_value="not json"))})
    with pytest.raises(InvalidClassificationError):
        classify_intent("Where is ORD-1001?", fake)


def test_untrusted_classification_cannot_invent_an_order_id(monkeypatch):
    from agentdesk.chat import service
    monkeypatch.setattr(
        service, "classify_intent",
        lambda message, router: (
            IntentClassification(intent="shipment_investigation", order_id="ORD-9999", confidence=0.98),
            "cloudflare",
        ),
    )
    response = answer_chat(
        ChatRequest(message="Where is my shipment?"),
        SyntheticOrderTools(),
        ModelRouter("mock"),
    )
    assert response.status == "needs_clarification"
    assert response.evidence is None


def test_provider_failure_never_silently_calls_paid_fallback(monkeypatch):
    from agentdesk.chat import service
    def fail(message, router):
        raise ProviderError("no provider")
    monkeypatch.setattr(service, "classify_intent", fail)
    response = answer_chat(
        ChatRequest(message="Where is ORD-1001?"),
        SyntheticOrderTools(),
        ModelRouter("hybrid"),
    )
    assert response.status == "model_unavailable"
    assert response.classification_provider == "cloudflare"
    assert response.evidence is None


def test_mock_classifier_is_not_real_inference():
    result = mock_classification("Track package ORD-1001")
    assert result.intent == "shipment_investigation"
    assert result.order_id == "ORD-1001"


def test_live_style_classifier_json_normalizes_and_validates():
    from agentdesk.chat.intent import classify_intent
    payload = json.dumps({
        "intent": "shipment_investigation",
        "order_id": "ORD-1001",
        "confidence": 0.98,
    })
    provider = Mock()
    provider.generate.return_value = payload
    result, route = classify_intent(
        "Where is ORD-1001?", ModelRouter("hybrid", {"cloudflare": provider})
    )
    assert result.order_id == "ORD-1001" and route == "cloudflare"
    provider.generate.assert_called_once()
