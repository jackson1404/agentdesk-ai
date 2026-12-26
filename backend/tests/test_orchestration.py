"""M4: separate routing destination, grounded plans, dependency and continuation behavior."""
import json
import sqlite3
import time
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from agentdesk.api import app
from agentdesk.chat.schemas import ChatRequest
from agentdesk.chat.service import answer_chat
from agentdesk.llm.router import ModelRouter
from agentdesk.orchestration.executor import execute
from agentdesk.orchestration.planner import validate_grounding
from agentdesk.orchestration.schemas import Plan
from agentdesk.orchestration.state import Continuations
from agentdesk.orchestration.workers import WORKERS
from agentdesk.tickets.store import TicketStore
from agentdesk.tools.synthetic import SyntheticOrderTools

client = TestClient(app)


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_MODE", "mock")
    monkeypatch.setenv("POLICY_MODE", "json")
    monkeypatch.setenv("TICKET_DB_PATH", str(tmp_path / "tickets.sqlite3"))


def send(message, **kwargs):
    response = client.post("/api/chat", json={"message": message, **kwargs})
    assert response.status_code == 200
    return response.json()


def test_one_product_no_id_and_policy():
    response = send("Where is my mouse? What is your refund policy?")
    assert response["intent"] == "orchestration"
    assert response["status"] == "draft_ready"
    assert response["order_id"] == "ORD-1002"
    assert {r["kind"] for r in response["task_results"]} == {"lookup", "shipment", "policy"}
    assert "RET-001" in response["answer"]


def test_multiple_products_and_policy_partial_resume_preserves_success():
    response = send("Where are my headphones and mouse? What is your refund policy?")
    assert response["status"] == "partial_result"
    selection = response["pending_selections"][0]
    assert len(selection["candidates"]) == 2
    assert {c["order_id"] for c in selection["candidates"]} == {"ORD-1001", "ORD-1003"}
    policy = next(r for r in response["task_results"] if r["kind"] == "policy")
    mouse = next(r for r in response["task_results"] if r["kind"] == "shipment" and r["status"] == "success")
    assert "ORD-1002" in mouse["summary"]
    args = dict(orchestration_token=response["orchestration_token"], orchestration_task_id=selection["task_id"])
    tampered = send("select", **args, orchestration_item_id="ORD-1005-1")
    assert tampered["status"] == "needs_clarification"
    selected = send("select", **args, orchestration_item_id="ORD-1003-1")
    assert selected["status"] == "draft_ready" and not selected["pending_selections"]
    assert next(r for r in selected["task_results"] if r["task_id"] == policy["task_id"]) == policy
    assert next(r for r in selected["task_results"] if r["task_id"] == mouse["task_id"]) == mouse
    assert "ORD-1003" in selected["answer"]
    assert send("select", **args, orchestration_item_id="ORD-1003-1")["status"] == "needs_clarification"


def test_natural_selection_requires_unique_candidate():
    response = send("Where are my headphones and mouse?")
    token = response["orchestration_token"]
    assert send("the headphones", orchestration_token=token)["status"] == "needs_clarification"
    resolved = send("ORD-1003", orchestration_token=token)
    assert resolved["status"] == "draft_ready"
    assert "ORD-1003" in resolved["answer"]


def test_unknown_product_does_not_hide_other_results():
    response = send("Where are my laptop and phone? What is your warranty policy?")
    assert response["status"] == "partial_result"
    assert "ORD-1005" in response["answer"]
    assert "phone" in response["answer"]
    assert "PRD-001" in response["answer"]


def test_latest_order_and_all_orders_without_id():
    latest = send("Where is my latest order?")
    assert latest["status"] == "draft_ready" and latest["order_id"] == "ORD-1005"
    all_orders = send("Show me all my recent orders.")
    assert all_orders["status"] == "draft_ready"
    assert all_orders["order_id"] is None
    assert all(f"ORD-100{i}" in all_orders["answer"] for i in range(1, 6))


@pytest.mark.parametrize("question,category", [
    ("What is your refund policy?", "return"),
    ("What is your warranty policy?", "product"),
    ("What is your shipment delay policy?", "shipment"),
])
def test_policy_only_does_not_lookup_orders(question, category):
    response = send(question)
    assert response["status"] == "draft_ready"
    assert all(r["kind"] == "policy" for r in response["task_results"])
    assert all(c["category"] == category for r in response["task_results"] for c in r["policy_sections"])


def test_order_independent_support_and_policy(tmp_path):
    response = send("I cannot log in. What is your warranty policy?")
    assert response["intent"] == "orchestration"
    assert len(response["ticket_previews"]) == 1
    assert response["ticket_previews"][0]["order_id"] is None
    assert not any(r["kind"] == "lookup" for r in response["task_results"])
    with sqlite3.connect(tmp_path / "tickets.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 0


def test_two_separate_ticket_drafts_confirm_independently(tmp_path):
    response = send("My mouse is broken and my laptop is damaged. What is your return policy?")
    assert response["status"] == "ticket_awaiting_confirmation"
    previews = response["ticket_previews"]
    assert {p["order_id"] for p in previews} == {"ORD-1002", "ORD-1005"}
    result = send("Confirm ticket", ticket_action="confirm", ticket_draft_id=previews[0]["draft_id"])
    assert result["status"] == "ticket_created"
    with sqlite3.connect(tmp_path / "tickets.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 1
    result = send("Cancel ticket", ticket_action="cancel", ticket_draft_id=previews[1]["draft_id"])
    assert result["status"] == "ticket_cancelled"


def test_customer_scope_protects_foreign_order(tmp_path):
    tools = SyntheticOrderTools()
    tools.orders["ORD-1002"]["customer_id"] = "ANOTHER-CUSTOMER"
    response = answer_chat(ChatRequest(message="Where is my mouse? What is your refund policy?"),
                           tools, ModelRouter("mock"), TicketStore(tmp_path / "db.sqlite3"))
    assert response.status == "partial_result"
    assert not any(c.order_id == "ORD-1002" for r in response.task_results for c in r.candidates)


def test_plan_rejects_duplicates_dangling_dependencies_and_invented_targets():
    lookup = {"id": "a", "kind": "lookup", "evidence": "my mouse", "product": "mouse"}
    ship = {"id": "b", "kind": "shipment", "evidence": "my mouse", "lookup_id": "a"}
    for tasks in [[lookup, lookup, ship], [lookup, dict(ship, lookup_id="missing")],
                  [lookup, dict(ship, lookup_id="b")]]:
        with pytest.raises(ValueError):
            Plan.model_validate({"tasks": tasks})
    plan = Plan.model_validate({"tasks": [dict(lookup, order_id="ORD-9999"), ship]})
    with pytest.raises(ValueError, match="Unverified order ID"):
        validate_grounding(plan, "Where is my mouse?")


def test_hosted_routing_planning_synthesis_use_designated_providers(tmp_path):
    cloud = Mock()
    cloud.generate.return_value = json.dumps({"intent": "orchestration", "order_id": None, "confidence": .99})
    azure = Mock()
    azure.generate.side_effect = [json.dumps({"tasks": [
        {"id": "a", "kind": "lookup", "evidence": "my mouse", "product": "mouse"},
        {"id": "b", "kind": "shipment", "evidence": "Where is my mouse?", "lookup_id": "a"},
        {"id": "p", "kind": "policy", "evidence": "refund policy", "category": "return"},
    ]}), "Your mouse (ORD-1002) is shipped. See the refund policy [RET-001 v1.0]."]
    response = answer_chat(ChatRequest(message="Where is my mouse? What is your refund policy?"),
                           SyntheticOrderTools(), ModelRouter("hybrid", {"azure": azure, "cloudflare": cloud}),
                           TicketStore(tmp_path / "db.sqlite3"))
    assert response.status == "draft_ready" and response.is_ai_draft
    assert response.classification_provider == "cloudflare"
    assert response.orchestration_provider == response.draft_provider == "azure"
    assert cloud.generate.call_count == 1 and azure.generate.call_count == 2


def test_invalid_hosted_plan_never_dispatches_workers(tmp_path):
    cloud = Mock(generate=Mock(return_value='{"intent":"orchestration","order_id":null,"confidence":0.99}'))
    azure = Mock(generate=Mock(return_value='{"tasks":[{"id":"x","kind":"shipment","evidence":"my mouse","lookup_id":"fake"}]}'))
    response = answer_chat(ChatRequest(message="Where is my mouse?"), SyntheticOrderTools(),
                           ModelRouter("hybrid", {"azure": azure, "cloudflare": cloud}),
                           TicketStore(tmp_path / "db.sqlite3"))
    assert response.status == "needs_clarification" and not response.task_results
    assert azure.generate.call_count == 1


def test_rag_failure_has_no_silent_json_fallback(monkeypatch):
    monkeypatch.setenv("POLICY_MODE", "rag")
    monkeypatch.setattr("agentdesk.orchestration.workers.JinaEmbedder", Mock(side_effect=RuntimeError("offline")))
    response = send("Where is my mouse? What is your refund policy?")
    assert response["status"] == "partial_result"
    policy = next(r for r in response["task_results"] if r["kind"] == "policy")
    assert policy["status"] == "error" and not policy["policy_sections"]


def test_timed_out_lookup_blocks_dependent_but_not_independent_worker(tmp_path, monkeypatch):
    original = WORKERS["lookup"]
    def slow(task, **kwargs):
        time.sleep(.15)
        return original(task, **kwargs)
    monkeypatch.setitem(WORKERS, "lookup", slow)
    plan = Plan.model_validate({"tasks": [
        {"id": "a", "kind": "lookup", "evidence": "my mouse", "product": "mouse"},
        {"id": "b", "kind": "shipment", "evidence": "my mouse", "lookup_id": "a"},
        {"id": "p", "kind": "policy", "evidence": "refund policy", "category": "return"},
    ]})
    results = execute(plan, tools=SyntheticOrderTools(), router=ModelRouter("mock"),
                      store=TicketStore(tmp_path / "db.sqlite3"), timeout=.05)
    assert results["a"].status == "timeout" and results["b"].status == "blocked"
    assert results["p"].status == "success"


def test_expired_continuation_is_rejected(monkeypatch):
    from agentdesk.orchestration import state
    continuations = Continuations()
    token = continuations.save(None, "test", None, {})
    monkeypatch.setattr(state, "monotonic", lambda: 1e20)
    with pytest.raises(ValueError, match="expired"):
        continuations.take(token, "a", "ORD-1001-1", SyntheticOrderTools())
