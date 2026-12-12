"""HTTP API tests: no cloud credentials or network requests."""
from fastapi.testclient import TestClient

from agentdesk.api import app

client = TestClient(app)


def test_health_endpoint(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_order_choices():
    response = client.get("/api/orders")
    assert response.status_code == 200
    ids = [item["order_id"] for item in response.json()["orders"]]
    assert ids == ["ORD-1001", "ORD-1002", "ORD-1003", "ORD-1004", "ORD-1005"]


def test_investigation_returns_trace_and_draft(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    response = client.post("/api/investigate", json={
        "order_id": "ORD-1001", "question": "Why is my parcel delayed?"
    })
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "draft_ready"
    assert data["model_route"] == "mock"
    assert data["evidence"]["delay_reason"] == "Distribution center delay"
    assert data["evidence"]["tool_trace"] == ["order_lookup", "carrier_lookup"]


def test_early_return_does_not_call_carrier(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    data = client.post("/api/investigate", json={
        "order_id": "ORD-1002", "question": "Where is my package?"
    }).json()
    assert data["evidence"]["tool_trace"] == ["order_lookup"]
    assert data["evidence"]["source"] == "order"


def test_unknown_evidence_needs_review_and_skips_model(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    data = client.post("/api/investigate", json={
        "order_id": "ORD-1004", "question": "Where is my parcel?"
    }).json()
    assert data["status"] == "needs_review"
    assert data["model_route"] is None
    assert data["evidence"]["review_required"]


def test_request_validation_rejects_missing_question():
    response = client.post("/api/investigate", json={"order_id": "ORD-1001"})
    assert response.status_code == 422


def test_request_validation_rejects_bad_order_id():
    response = client.post("/api/investigate", json={
        "order_id": "../secrets", "question": "test"
    })
    assert response.status_code == 422


def test_invalid_order_requires_review(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    response = client.post("/api/investigate", json={
        "order_id": "ORD-9999", "question": "Where is my parcel?"
    })
    assert response.status_code == 200
    assert response.json()["status"] == "needs_review"
